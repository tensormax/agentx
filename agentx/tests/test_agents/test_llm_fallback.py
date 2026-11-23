"""Offline coverage for primary/fallback OpenRouter credential handling."""

from app.config import Settings
from app.llm import client as llm_client


class CreditExhausted(Exception):
    status_code = 402


def _settings(**overrides: str) -> Settings:
    return Settings(LOG_LEVEL="WARNING", **overrides)


def test_fallback_key_used_when_primary_credits_are_exhausted(monkeypatch):
    used: list[str] = []

    def fake_completion(prompt: str, *, api_key: str, **kwargs) -> str:
        used.append(api_key)
        if api_key == "primary-key":
            raise CreditExhausted("payment required")
        return "fallback answer"

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: _settings(
            OPENROUTER_API_KEY="primary-key",
            OPENROUTER_FALLBACK_API_KEY="fallback-key",
        ),
    )
    monkeypatch.setattr(llm_client, "_create_completion", fake_completion)

    assert llm_client.call_llm("hello") == "fallback answer"
    assert used == ["primary-key", "fallback-key"]


def test_fallback_key_works_without_a_primary_key(monkeypatch):
    used: list[str] = []

    def fake_completion(prompt: str, *, api_key: str, **kwargs) -> str:
        used.append(api_key)
        return "only fallback configured"

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: _settings(OPENROUTER_FALLBACK_API_KEY="fallback-key"),
    )
    monkeypatch.setattr(llm_client, "_create_completion", fake_completion)

    assert llm_client.call_llm("hello") == "only fallback configured"
    assert used == ["fallback-key"]


def test_identical_keys_are_not_called_twice(monkeypatch):
    used: list[str] = []

    def fake_completion(prompt: str, *, api_key: str, **kwargs) -> str:
        used.append(api_key)
        return "same key"

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: _settings(
            OPENROUTER_API_KEY="shared-key",
            OPENROUTER_FALLBACK_API_KEY="shared-key",
        ),
    )
    monkeypatch.setattr(llm_client, "_create_completion", fake_completion)

    assert llm_client.call_llm("hello") == "same key"
    assert used == ["shared-key"]


def test_all_keys_failing_degrades_cleanly(monkeypatch):
    used: list[str] = []

    def fake_completion(prompt: str, *, api_key: str, **kwargs) -> str:
        used.append(api_key)
        raise CreditExhausted("payment required")

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: _settings(
            OPENROUTER_API_KEY="primary-key",
            OPENROUTER_FALLBACK_API_KEY="fallback-key",
        ),
    )
    monkeypatch.setattr(llm_client, "_create_completion", fake_completion)

    result = llm_client.call_llm("hello")
    assert result.startswith(llm_client.FALLBACK_PREFIX)
    assert used == ["primary-key", "fallback-key"]


def test_retry_policy_skips_credit_errors_but_retries_rate_limits():
    assert llm_client._is_retryable_error(CreditExhausted()) is False

    class RateLimited(Exception):
        status_code = 429

    assert llm_client._is_retryable_error(RateLimited()) is True
