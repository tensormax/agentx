"""Single, swappable wrapper around OpenRouter's OpenAI-compatible API.

All downstream code calls ``call_llm(prompt, **kwargs)`` and never imports the
OpenAI SDK directly. ``OPENROUTER_API_KEY`` is tried first; when it fails
(credits exhausted, revoked key, rate limit, timeout, etc.) the request is
retried with ``OPENROUTER_FALLBACK_API_KEY``. With neither key configured,
calls degrade to a deterministic fallback string instead of crashing a workflow.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import openai
from openai import OpenAI
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import Settings, get_settings
from app.core.logging import get_logger

# Imported after app.config so .env is loaded before LangSmith reads os.environ.
from langsmith.wrappers import wrap_openai

logger = get_logger("llm")

FALLBACK_PREFIX = "[LLM UNAVAILABLE]"
FALLBACK_MESSAGE = (
    f"{FALLBACK_PREFIX} Automated analysis is temporarily unavailable. "
    "Please retry later or have a qualified professional review this matter."
)

# Auth/credit errors should switch keys immediately rather than burn retries.
# Transient errors are retried within the current key before switching.
_RETRYABLE_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})


def _is_retryable_error(exc: BaseException) -> bool:
    """Return True only for errors where retrying the same key can help."""

    if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and status in _RETRYABLE_STATUSES


def _describe_error(exc: BaseException | None) -> str:
    """Summarise an error without echoing credentials or response bodies."""

    if exc is None:
        return "unknown error"
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    return f"{name} (HTTP {status})" if isinstance(status, int) else name


@lru_cache(maxsize=4)
def _get_client(api_key: str, base_url: str, timeout: float) -> OpenAI:
    """Build/cache one traced OpenAI client per credential; keys are never logged."""

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
        max_retries=0,  # tenacity owns retry/backoff policy
    )
    # LangSmith records each chat completion as a nested LLM span when
    # LANGSMITH_TRACING=true; wrapping is inert when tracing is disabled.
    return wrap_openai(client, chat_name="AgentX LLM")


def _configured_keys(settings: Settings) -> list[tuple[str, str]]:
    """Return configured keys in priority order, de-duplicated and stripped."""

    candidates = (
        ("primary", settings.OPENROUTER_API_KEY),
        ("fallback", settings.OPENROUTER_FALLBACK_API_KEY),
    )
    keys: list[tuple[str, str]] = []
    seen: set[str] = set()
    for label, value in candidates:
        key = (value or "").strip()
        if key and key not in seen:
            seen.add(key)
            keys.append((label, key))
    return keys


@retry(
    stop=stop_after_attempt(get_settings().LLM_MAX_RETRIES),
    wait=wait_exponential(multiplier=0.5, max=4),
    retry=retry_if_exception(_is_retryable_error),
    reraise=True,
)
def _create_completion(
    prompt: str,
    *,
    api_key: str,
    system: str | None,
    temperature: float,
    max_tokens: int,
    model: str | None,
) -> str:
    settings = get_settings()
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    client = _get_client(
        api_key,
        settings.OPENROUTER_BASE_URL,
        settings.LLM_TIMEOUT_SECONDS,
    )
    response = client.chat.completions.create(
        model=model or settings.OPENROUTER_MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    content = response.choices[0].message.content if response.choices else None
    return (content or "").strip()


def call_llm(prompt: str, **kwargs: Any) -> str:
    """Send a prompt to OpenRouter, falling back to the secondary key.

    Supported kwargs: ``system``, ``temperature``, ``max_tokens``, ``model``.
    Unknown kwargs are ignored so callers stay forward-compatible.
    """

    settings = get_settings()
    keys = _configured_keys(settings)
    if not keys:
        logger.warning("LLM call skipped: no OpenRouter API key is configured")
        return FALLBACK_MESSAGE

    params: dict[str, Any] = {
        "system": kwargs.get("system"),
        "temperature": float(kwargs.get("temperature", 0.2)),
        "max_tokens": int(kwargs.get("max_tokens", settings.LLM_MAX_TOKENS)),
        "model": kwargs.get("model"),
    }

    last_error: BaseException | None = None
    for label, api_key in keys:
        try:
            return _create_completion(prompt, api_key=api_key, **params)
        except Exception as exc:  # noqa: BLE001 - resilience boundary
            last_error = exc
            logger.warning("LLM attempt using %s key failed: %s", label, _describe_error(exc))

    logger.error("LLM call failed with every configured key: %s", _describe_error(last_error))
    return FALLBACK_MESSAGE
