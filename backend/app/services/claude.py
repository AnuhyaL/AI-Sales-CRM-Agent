"""Claude provider, built on the official Anthropic Python SDK.

Used when LLM_PROVIDER=anthropic. Covers structured extraction (messages.parse with a Pydantic
schema), plain text generation, and the tool-calling loop behind the sales assistant.
"""
import json
import logging
from functools import lru_cache
from typing import Callable, TypeVar

import anthropic
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Server-side refusal fallback: a declined request is re-run on Anthropic's recommended fallback model
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-1", "claude-sonnet-5-5"}
MAX_TOKENS = 16000


class ClaudeRefusal(RuntimeError):
    pass


@lru_cache
def get_client() -> anthropic.Anthropic:
    s = get_settings()
    return anthropic.Anthropic(api_key=s.anthropic_api_key or None, timeout=s.llm_timeout_seconds, max_retries=2)


def _request_kwargs(effort: str) -> dict:
    model = get_settings().anthropic_model
    kwargs = {"model": model, "max_tokens": MAX_TOKENS, "output_config": {"effort": effort}, "betas": []}
    if model in FALLBACK_MODELS:
        kwargs["betas"] = [FALLBACK_BETA]
        kwargs["fallbacks"] = "default"
    return kwargs


def _check(response) -> None:
    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None) if response.stop_details else None
        raise ClaudeRefusal(f"Claude declined the request (category: {category})")


def _text(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text").strip()


def structured(prompt: str, schema: type[T], effort: str = "low") -> T:
    """Schema-constrained output, validated into the Pydantic model."""
    response = get_client().beta.messages.parse(
        messages=[{"role": "user", "content": prompt}], output_format=schema, **_request_kwargs(effort))
    _check(response)
    return response.parsed_output


def text(prompt: str, effort: str = "low") -> str:
    response = get_client().beta.messages.create(messages=[{"role": "user", "content": prompt}], **_request_kwargs(effort))
    _check(response)
    return _text(response)


def run_tool_loop(system: str, messages: list[dict], tools: list[dict], execute: Callable[[str, dict], str],
                  max_rounds: int = 5, effort: str = "medium") -> str:
    """Manual agentic loop: Claude picks CRM tools, we execute them and return results until it answers."""
    client = get_client()
    for _ in range(max_rounds):
        response = client.beta.messages.create(system=system, messages=messages, tools=tools, **_request_kwargs(effort))
        _check(response)
        # Append the full content (thinking + tool_use blocks) unchanged so the next turn stays valid
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "pause_turn":
            continue
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            return _text(response) or "I couldn't produce an answer for that."
        results = []
        for block in tool_uses:
            try:
                output, is_error = execute(block.name, dict(block.input)), False
            except Exception as exc:  # report tool failures back to Claude instead of crashing
                logger.exception("Assistant tool %s failed", block.name)
                output, is_error = json.dumps({"error": str(exc)}), True
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error})
        messages.append({"role": "user", "content": results})  # all results in one message
    return "I couldn't complete that request within the allowed number of steps. Please try rephrasing."
