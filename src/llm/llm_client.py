"""
llm_client.py — AWS Bedrock LLM client for the Virtual Airline system.

Uses the Bedrock Converse API with DeepSeek V3.2 as the single model.

Usage:
    from src.llm import LLMClient, LLMModel, ChatMessage

    client = LLMClient()
    reply  = client.invoke("What airports do we serve in NZ?")

    # With conversation history
    messages = [ChatMessage.user("Plan a flight from EGNX to NZAA.")]
    reply = client.invoke(messages, model=LLMModel.DEFAULT)
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger(__name__)


class LLMModel(str, Enum):
    """Available Bedrock models. Values are resolved at runtime from secrets."""
    DEFAULT = "default"  # DeepSeek V3.2 — single model for all tasks
    # Legacy aliases kept for call-site compatibility
    SONNET  = "default"
    HAIKU   = "default"


@dataclass
class ChatMessage:
    """A single conversation turn."""
    role:    str           # "user" | "assistant"
    content: str

    @staticmethod
    def user(text: str) -> "ChatMessage":
        return ChatMessage(role="user", content=text)

    @staticmethod
    def assistant(text: str) -> "ChatMessage":
        return ChatMessage(role="assistant", content=text)

    def to_bedrock(self) -> dict:
        return {"role": self.role, "content": [{"text": self.content}]}


class LLMClient:
    """
    Thin wrapper around the AWS Bedrock Converse API.

    Resolves model IDs from SecretsConfig so the rest of the codebase
    never hard-codes a model string.
    """

    def __init__(self) -> None:
        from src.config.secrets import secrets
        self._model_ids = {
            LLMModel.DEFAULT: secrets.BEDROCK_MODEL_ID,
        }
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=secrets.BEDROCK_REGION,
        )
        log.info(
            "LLMClient ready  region=%s  model=%s",
            secrets.BEDROCK_REGION,
            self._model_ids[LLMModel.DEFAULT],
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def invoke(
        self,
        messages:     str | list[ChatMessage],
        system:       str | None = None,
        model:        LLMModel = LLMModel.DEFAULT,
        max_tokens:   int = 1024,
        temperature:  float = 0.1,
    ) -> str:
        """
        Send a conversation to the model and return the reply text.

        `messages` can be a plain string (single user turn) or a list of
        ChatMessage objects for multi-turn conversations.
        """
        if isinstance(messages, str):
            messages = [ChatMessage.user(messages)]

        bedrock_messages = [m.to_bedrock() for m in messages]
        model_id         = self._model_ids[model]

        kwargs: dict[str, Any] = {
            "modelId":          model_id,
            "messages":         bedrock_messages,
            "inferenceConfig":  {
                "maxTokens":   max_tokens,
                "temperature": temperature,
            },
        }
        if system:
            kwargs["system"] = [{"text": system}]

        log.debug("Invoking %s  turns=%d", model_id, len(bedrock_messages))
        try:
            response = self._client.converse(**kwargs)
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            msg  = exc.response["Error"]["Message"]
            raise RuntimeError(f"Bedrock error [{code}]: {msg}") from exc

        reply = response["output"]["message"]["content"][0]["text"]
        usage = response.get("usage", {})
        log.debug(
            "Response received  in=%s  out=%s tokens",
            usage.get("inputTokens"), usage.get("outputTokens"),
        )
        return reply

    def invoke_json(
        self,
        messages:    str | list[ChatMessage],
        system:      str | None = None,
        model:       LLMModel = LLMModel.DEFAULT,
        max_tokens:  int = 1024,
        temperature: float = 0.1,
    ) -> dict:
        """
        Like `invoke()` but parses the reply as JSON.
        Raises ValueError if the reply is not valid JSON.
        """
        reply = self.invoke(messages, system=system, model=model,
                            max_tokens=max_tokens, temperature=temperature)
        cleaned = self._strip_fences(reply)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Model did not return valid JSON.\nReply: {reply}"
            ) from exc

    def invoke_with_tools(
        self,
        user_message:   str,
        tool_executor,                    # callable(name: str, args: dict) → Any
        tools:          list[dict],       # Bedrock toolSpec list from MCPToolClient
        system:         str | None = None,
        model:          LLMModel = LLMModel.DEFAULT,
        max_tokens:     int = 4096,
        max_iterations: int = 20,
        tool_choice:    dict | None = None,  # e.g. {"any": {}} forces ≥1 tool call
    ) -> tuple[str, list[dict]]:
        """
        Run an agentic loop using Bedrock's native tool-use API.

        Claude calls tools via ``tool_executor``, results are fed back,
        and the loop continues until Claude returns a text response.

        Args:
            user_message:   Initial user turn sent to Claude.
            tool_executor:  Callable(tool_name, args_dict) → result.
                            Typically ``MCPToolClient.call_tool``.
            tools:          Bedrock toolSpec list (from
                            ``MCPToolClient.tool_schemas_for_bedrock()``).
            system:         Optional system prompt.
            model:          Bedrock model to use.
            max_tokens:     Max tokens per LLM call.
            max_iterations: Safety cap on tool-call rounds.

        Returns:
            (final_text, tool_call_log) where tool_call_log is a list of
            dicts with keys: tool, input, success, [error].
        """
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": [{"text": user_message}]}
        ]
        tool_calls_log: list[dict] = []
        model_id = self._model_ids[model]

        for iteration in range(max_iterations):
            kwargs: dict[str, Any] = {
                "modelId":         model_id,
                "messages":        messages,
                "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0.1},
                "toolConfig":      {"tools": tools},
            }
            # Apply tool_choice only on the first call so Claude is forced to
            # use a tool rather than returning a planning monologue. Subsequent
            # iterations (with tool results in the conversation) use auto.
            if tool_choice and iteration == 0:
                kwargs["toolConfig"]["toolChoice"] = tool_choice
            if system:
                kwargs["system"] = [{"text": system}]

            try:
                response = self._client.converse(**kwargs)
            except Exception as exc:
                raise RuntimeError(f"Bedrock converse error: {exc}") from exc

            output_msg  = response["output"]["message"]
            stop_reason = response.get("stopReason", "")
            messages.append(output_msg)

            log.debug("Iteration %d  stop_reason=%s", iteration, stop_reason)

            # ── Final text response ───────────────────────────────────────────
            if stop_reason in ("end_turn", "max_tokens"):
                parts = [
                    c["text"]
                    for c in output_msg.get("content", [])
                    if "text" in c
                ]
                return "\n".join(parts), tool_calls_log

            # ── Tool use round ────────────────────────────────────────────────
            if stop_reason == "tool_use":
                tool_results: list[dict] = []
                for block in output_msg.get("content", []):
                    if "toolUse" not in block:
                        continue
                    tu          = block["toolUse"]
                    tool_name   = tu["name"]
                    tool_input  = tu["input"]
                    tool_use_id = tu["toolUseId"]

                    log.info("  → tool %s(%s)", tool_name, tool_input)
                    try:
                        raw    = tool_executor(tool_name, tool_input)
                        result = json.dumps(raw) if not isinstance(raw, str) else raw
                        tool_calls_log.append({"tool": tool_name, "input": tool_input, "success": True, "result": raw})
                        tool_results.append({
                            "toolResult": {
                                "toolUseId": tool_use_id,
                                "content":   [{"text": result}],
                                "status":    "success",
                            }
                        })
                    except Exception as exc:
                        err = str(exc)
                        log.warning("  ✗ tool %s failed: %s", tool_name, err)
                        tool_calls_log.append({"tool": tool_name, "input": tool_input, "success": False, "error": err})
                        tool_results.append({
                            "toolResult": {
                                "toolUseId": tool_use_id,
                                "content":   [{"text": f"Error: {err}"}],
                                "status":    "error",
                            }
                        })

                messages.append({"role": "user", "content": tool_results})
            else:
                break  # unexpected stop reason

        return "Max iterations reached", tool_calls_log

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _strip_fences(text: str) -> str:
        """Extract JSON from LLM reply — handles code fences and trailing notes."""
        stripped = text.strip()
        # Find the first { and last } to extract just the JSON object
        start = stripped.find("{")
        end   = stripped.rfind("}")
        if start != -1 and end != -1 and end > start:
            return stripped[start:end + 1]
        return stripped
