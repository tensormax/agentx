"""Offline checks for LangSmith wiring (no traces are sent)."""

from app.llm import client as llm_client


def test_openai_clients_are_wrapped_for_langsmith_spans(monkeypatch):
    """Every cached LLM client passes through wrap_openai, not bare OpenAI."""

    wrapped: list[tuple[object, dict]] = []

    def fake_wrap(client, **kwargs):
        wrapped.append((client, kwargs))
        return client

    monkeypatch.setattr(llm_client, "wrap_openai", fake_wrap)
    llm_client._get_client.cache_clear()
    try:
        client = llm_client._get_client(
            "langsmith-wrap-test-key", "https://example.invalid", 1.0
        )
        assert wrapped and wrapped[0][0] is client
        assert wrapped[0][1].get("chat_name") == "AgentX LLM"
    finally:
        llm_client._get_client.cache_clear()
