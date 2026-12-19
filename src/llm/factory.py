"""
factory.py — pick the LLM provider from configuration.

    LLM_PROVIDER=bedrock    (default) AWS Bedrock, src/llm/llm_client.py
    LLM_PROVIDER=anthropic  Claude through the Anthropic API, anthropic_client.py
    LLM_PROVIDER=gemini     not built yet (todo 15.x)

The deployment (Terraform for GCP, the AWS scripts for AWS) sets LLM_PROVIDER,
so the same code runs on either cloud.
"""

from __future__ import annotations

import os


def create_llm_client():
    provider = os.environ.get("LLM_PROVIDER", "bedrock").strip().lower()
    if provider == "bedrock":
        from .llm_client import LLMClient
        return LLMClient()
    if provider == "anthropic":
        from .anthropic_client import AnthropicLLMClient
        return AnthropicLLMClient()
    if provider == "gemini":
        raise NotImplementedError("The Gemini adapter is not built yet; use LLM_PROVIDER=anthropic.")
    raise ValueError(f"Unknown LLM_PROVIDER {provider!r} (expected bedrock, anthropic or gemini)")
