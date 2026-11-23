"""Shared pytest fixtures.

Tests run fully offline: no OpenRouter key, no network calls. Agent-level tests
inject a deterministic fake LLM; API/orchestrator tests exercise the real graph
with the built-in fallback response.
"""

from __future__ import annotations

import asyncio
import io
import os

from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from pypdf import PdfWriter

# Environment takes precedence over .env, guaranteeing offline tests even if a
# developer has a real key in their local .env file.
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["OPENROUTER_FALLBACK_API_KEY"] = ""
os.environ.setdefault("LOG_LEVEL", "WARNING")
# LangSmith must never receive traces from the offline suite, even when a
# developer has tracing enabled in their local .env.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGSMITH_API_KEY"] = ""
# Chat history must stay offline by default; enable it explicitly with
# POSTGRES_INTEGRATION=1 for live Postgres tests.
if os.environ.get("POSTGRES_INTEGRATION") != "1":
    os.environ["DATABASE_URL"] = ""
elif os.name == "nt":
    # psycopg's async driver needs SelectorEventLoop; pytest's Windows default
    # is ProactorEventLoop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.core.logging import get_task_log_store
from app.main import app
from app.memory.backends.in_memory import InMemoryStore
from scripts.seed_agents import seed_agents

get_settings.cache_clear()


@pytest.fixture
def memory_store() -> InMemoryStore:
    return InMemoryStore()


@pytest.fixture
def manager(memory_store: InMemoryStore):
    return seed_agents(memory_store)


@pytest.fixture
def make_pdf():
    """Build tiny in-memory PDFs with selectable page text (no fixture files)."""

    def _make(pages: list[str], *, password: str | None = None) -> bytes:
        writer = PdfWriter()
        for text in pages:
            page = writer.add_blank_page(width=612, height=792)
            stream = DecodedStreamObject()
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.set_data(f"BT /F1 12 Tf 72 700 Td ({escaped}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
            page[NameObject("/Resources")] = writer._add_object(
                DictionaryObject(
                    {
                        NameObject("/Font"): DictionaryObject(
                            {
                                NameObject("/F1"): DictionaryObject(
                                    {
                                        NameObject("/Type"): NameObject("/Font"),
                                        NameObject("/Subtype"): NameObject("/Type1"),
                                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                                    }
                                )
                            }
                        )
                    }
                )
            )
        if password:
            writer.encrypt(password)
        buffer = io.BytesIO()
        writer.write(buffer)
        return buffer.getvalue()

    return _make


@pytest.fixture
def mock_llm(monkeypatch: pytest.MonkeyPatch):
    """Replace each agent module's imported call_llm with a deterministic stub."""

    def fake_call_llm(prompt: str, **kwargs) -> str:
        return "Mocked legal analysis: " + prompt.splitlines()[0][:80]

    for module in (
        "app.agents.contract_review",
        "app.agents.case_analysis",
        "app.agents.risk_analysis",
    ):
        monkeypatch.setattr(f"{module}.call_llm", fake_call_llm)
    monkeypatch.setattr(
        "app.orchestrator.graph.synthesize_outputs",
        lambda query, outputs, **kwargs: f"Mocked synthesis of {len(outputs)} agent reports",
    )
    return fake_call_llm


@pytest.fixture
def client():
    get_task_log_store().clear()
    with TestClient(app) as test_client:
        yield test_client
