"""Configurable LLM provider: Claude (Anthropic SDK), Groq, any OpenAI-compatible endpoint, or disabled."""
import logging
from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def is_anthropic() -> bool:
    s = get_settings()
    return s.llm_provider == "anthropic" and s.llm_enabled


@lru_cache
def get_llm():
    """Return a LangChain chat model for Groq/OpenAI-compatible providers, or None."""
    settings = get_settings()
    if not settings.llm_enabled or settings.llm_provider == "anthropic":
        return None
    try:
        if settings.llm_provider == "groq":
            from langchain_groq import ChatGroq
            return ChatGroq(
                api_key=settings.groq_api_key,
                model=settings.groq_model,
                temperature=settings.llm_temperature,
                timeout=settings.llm_timeout_seconds,
                max_retries=2,
            )
        if settings.llm_provider == "openai":
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                api_key=settings.openai_api_key or "not-needed",
                base_url=settings.openai_base_url or None,
                model=settings.openai_model,
                temperature=settings.llm_temperature,
                timeout=settings.llm_timeout_seconds,
                max_retries=2,
            )
    except Exception:  # pragma: no cover - misconfiguration
        logger.exception("Failed to initialise LLM provider %s", settings.llm_provider)
    return None


def llm_available() -> bool:
    return is_anthropic() or get_llm() is not None


def structured_completion(prompt: str, schema: type[T]) -> T:
    """Schema-validated output from whichever provider is configured. Raises on failure."""
    if is_anthropic():
        from app.services import claude
        return claude.structured(prompt, schema)
    result = get_llm().with_structured_output(schema, method="function_calling").invoke(prompt)
    return schema.model_validate(result) if isinstance(result, dict) else result


def text_completion(prompt: str) -> str:
    if is_anthropic():
        from app.services import claude
        return claude.text(prompt)
    return get_llm().invoke(prompt).content.strip()


def llm_status() -> dict:
    settings = get_settings()
    model = {"groq": settings.groq_model, "openai": settings.openai_model,
             "anthropic": settings.anthropic_model}.get(settings.llm_provider)
    enabled = llm_available()
    return {
        "provider": settings.llm_provider,
        "model": model if settings.llm_enabled else None,
        "enabled": enabled,
        "mode": "llm" if enabled else "deterministic fallback",
    }
