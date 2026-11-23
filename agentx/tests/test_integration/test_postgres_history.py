"""Live Postgres history check (run with POSTGRES_INTEGRATION=1)."""

from __future__ import annotations

import asyncio
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("POSTGRES_INTEGRATION") != "1",
    reason="requires a running Postgres and DATABASE_URL",
)


def test_task_persists_prompt_response_and_generates_title(mock_llm, client):
    created = client.post("/conversations", json={})
    assert created.status_code == 201
    conversation = created.json()
    assert conversation["title"] == "New conversation"

    submitted = client.post(
        "/tasks",
        json={
            "conversation_id": conversation["id"],
            "input_data": {"query": "Summarise fiduciary duties in Delaware."},
        },
    )
    assert submitted.status_code == 202
    task_id = submitted.json()["task_id"]

    runner = client.app.state.task_runner
    final = asyncio.run(runner.wait_for(task_id, timeout=30))
    assert final.status == "complete"

    messages = client.get(f"/conversations/{conversation['id']}/messages")
    assert messages.status_code == 200
    rows = messages.json()
    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert rows[0]["content"] == "Summarise fiduciary duties in Delaware."
    assert rows[1]["content"]
    assert rows[1]["agent_trace"]["task_id"] == task_id

    recent = client.get("/conversations").json()
    assert recent[0]["id"] == conversation["id"]
    assert recent[0]["title"] == "Summarise fiduciary duties in Delaware."


def test_pdf_upload_persists_prompt_and_response(mock_llm, client, make_pdf):
    created = client.post("/conversations", json={})
    conversation_id = created.json()["id"]

    submitted = client.post(
        "/tasks/upload",
        files={
            "file": (
                "agreement.pdf",
                make_pdf(["The supplier shall indemnify all losses."]),
                "application/pdf",
            )
        },
        data={
            "query": "Review this agreement for indemnities.",
            "conversation_id": conversation_id,
        },
    )
    assert submitted.status_code == 202
    assert submitted.json()["conversation_id"] == conversation_id

    runner = client.app.state.task_runner
    final = asyncio.run(runner.wait_for(submitted.json()["task_id"], timeout=30))
    assert final.status == "complete"

    rows = client.get(f"/conversations/{conversation_id}/messages").json()
    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert rows[0]["attachments"]["filename"] == "agreement.pdf"
    assert rows[1]["agent_trace"]["task_id"] == submitted.json()["task_id"]

    recent = client.get("/conversations").json()
    assert recent[0]["title"] == "Review this agreement for indemnities."
