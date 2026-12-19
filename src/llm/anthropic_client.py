"""
anthropic_client.py — Claude (Anthropic API) LLM client for NWC.

Drop-in alternative to the Bedrock ``LLMClient`` in llm_client.py: the same
``invoke`` / ``invoke_json`` / ``invoke_with_tools`` methods and the same
Bedrock-style tool list from ``MCPToolClient.tool_schemas_for_bedrock()``, so
the agents need no changes beyond picking the client through
``src.llm.factory.create_llm_client()``.

Configuration (environment):
    ANTHROPIC_API_KEY  API key (on GCP: injected from Secret Manager)
    LLM_MODEL          model id, default claude-haiku-5-5
    LLM_EFFORT         low | medium | high | xhigh | max, default medium

Notes for the current Claude models:
  * thinking is adaptive and on by default, so ``temperature`` is not sent
    (a non-default value is rejected) and ``max_tokens`` gets a floor so the
    thinking does not eat the whole reply;
  * Bedrock's forced ``tool_choice`` ({"any": {}}) becomes an instruction in
    the system prompt instead of a forced choice;
  * the assistant turn is appended back whole (thinking blocks included), as
    the API expects inside a tool loop.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import anthropic

from .llm_client import ChatMessage, LLMModel

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-5-5"
MIN_MAX_TOKENS = 16000       # room for adaptive thinking plus the reply
FORCE_TOOL_NOTE = (
    "Start by calling one of the tools. Do not answer or plan in prose "
    "before you have used the tools."
)


class AnthropicLLMClient:
    """Claude through the Anthropic Messages API (official ``anthropic`` SDK)."""

    def __init__(self, model: str | None = None, effort: str | None = None) -> None:
        self.model = model or os.environ.get("LLM_MODEL") or DEFAULT_MODEL
        self.effort = effort or os.environ.get("LLM_EFFORT") or "medium"
        self._client = anthropic.Anthropic()   # reads ANTHROPIC_API_KEY
        log.info("AnthropicLLMClient ready  model=%s  effort=%s", self.model, self.effort)

    # ── Public API (same shape as the Bedrock LLMClient) ─────────────────────

    def invoke(
        self,
        messages:    str | list[ChatMessage],
        system:      str | None = None,
        model:       LLMModel = LLMModel.DEFAULT,      # kept for call-site compatibility
        max_tokens:  int = 1024,
        temperature: float = 0.1,                      # ignored: see module notes
    ) -> str:
        if isinstance(messages, str):
            messages = [ChatMessage.user(messages)]
        response = self._create(
            messages=[{"role": m.role, "content": m.content} for m in messages],
            system=system,
            max_tokens=max_tokens,
        )
        return _text_of(response)

    def invoke_json(
        self,
        messages:    str | list[ChatMessage],
        system:      str | None = None,
        model:       LLMModel = LLMModel.DEFAULT,
        max_tokens:  int = 1024,
        temperature: float = 0.1,
    ) -> dict:
        reply = self.invoke(messages, system=system, max_tokens=max_tokens)
        cleaned = _strip_fences(reply)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model did not return valid JSON.\nReply: {reply}") from exc

    def invoke_with_tools(
        self,
        user_message:   str,
        tool_executor,                     # callable(name: str, args: dict) -> Any
        tools:          list[dict],        # Bedrock toolSpec list from MCPToolClient
        system:         str | None = None,
        model:          LLMModel = LLMModel.DEFAULT,
        max_tokens:     int = 4096,
        max_iterations: int = 20,
        tool_choice:    dict | None = None,
    ) -> tuple[str, list[dict]]:
        """Agentic loop: Claude calls tools through ``tool_executor`` until it
        answers in text. Returns (final_text, tool_call_log)."""
        claude_tools = [_tool_from_bedrock(t) for t in tools]
        if tool_choice:
            system = f"{system}\n\n{FORCE_TOOL_NOTE}" if system else FORCE_TOOL_NOTE

        messages: list[dict[str, Any]] = [{"role": "user", "content": user_message}]
        tool_calls_log: list[dict] = []

        for iteration in range(max_iterations):
            response = self._create(
                messages=messages, system=system, max_tokens=max_tokens, tools=claude_tools,
            )
            messages.append({"role": "assistant", "content": response.content})
            log.debug("Iteration %d  stop_reason=%s", iteration, response.stop_reason)

            if response.stop_reason != "tool_use":
                if response.stop_reason == "max_tokens":
                    log.warning("Reply cut off at max_tokens (iteration %d)", iteration)
                return _text_of(response), tool_calls_log

            # Every tool result of this round goes back in ONE user message.
            results: list[dict] = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                log.info("  -> tool %s(%s)", block.name, block.input)
                try:
                    raw = tool_executor(block.name, block.input)
                    text = raw if isinstance(raw, str) else json.dumps(raw, default=str)
                    tool_calls_log.append({"tool": block.name, "input": block.input,
                                           "success": True, "result": raw})
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": text})
                except Exception as exc:  # report the failure to the model, keep going
                    err = str(exc)
                    log.warning("  x tool %s failed: %s", block.name, err)
                    tool_calls_log.append({"tool": block.name, "input": block.input,
                                           "success": False, "error": err})
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": f"Error: {err}", "is_error": True})
            messages.append({"role": "user", "content": results})

        return "Max iterations reached", tool_calls_log

    # ── Internals ────────────────────────────────────────────────────────────

    def _create(self, *, messages, system, max_tokens, tools=None):
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max(max_tokens, MIN_MAX_TOKENS),
            "messages": messages,
            "output_config": {"effort": self.effort},
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.RateLimitError as exc:
            raise RuntimeError(f"Anthropic rate limit (after retries): {exc.message}") from exc
        except anthropic.APIStatusError as exc:
            raise RuntimeError(f"Anthropic API error [{exc.status_code}]: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise RuntimeError(f"Anthropic connection error: {exc}") from exc

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise RuntimeError(f"Claude declined the request: {details}")
        usage = response.usage
        log.debug("Claude reply  in=%s  out=%s tokens", usage.input_tokens, usage.output_tokens)
        return response


def _text_of(response) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text")


def _tool_from_bedrock(tool: dict) -> dict:
    """Bedrock {"toolSpec": {name, description, inputSchema: {json}}} -> Claude tool."""
    spec = tool.get("toolSpec", tool)
    schema = spec.get("inputSchema", {})
    schema = schema.get("json", schema) or {"type": "object", "properties": {}}
    return {"name": spec["name"], "description": spec.get("description", ""), "input_schema": schema}


def _strip_fences(text: str) -> str:
    """Extract the JSON object from a reply that may carry code fences or notes."""
    stripped = text.strip()
    start, end = stripped.find("{"), stripped.rfind("}")
    if start != -1 and end > start:
        return stripped[start:end + 1]
    return stripped
