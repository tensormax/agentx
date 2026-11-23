"""Chat-history API and title generation tests (offline by default)."""

from __future__ import annotations

import os

import pytest

from app.services.history_service import (
    DEFAULT_TITLE,
    generate_conversation_title,
)


def test_generate_conversation_title_from_first_sentence():
    assert generate_conversation_title("  review the indemnity clause. then check caps ") == (
        "Review the indemnity clause."
    )
    assert generate_conversation_title("") == DEFAULT_TITLE
    long = " ".join(["review"] * 40)
    assert generate_conversation_title(long).endswith("…")
    assert len(generate_conversation_title(long)) <= 71


@pytest.mark.skipif(
    os.environ.get("POSTGRES_INTEGRATION") == "1",
    reason="history is enabled during live Postgres runs",
)
def test_conversation_endpoints_report_disabled_history(client):
    response = client.get("/conversations")
    assert response.status_code == 503
    assert response.json()["error"] == "HistoryUnavailable"

    created = client.post("/conversations", json={"title": "Test"})
    assert created.status_code == 503

    health = client.get("/health").json()
    assert health["history_status"] == "disabled"
