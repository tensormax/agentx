"""PDF upload uses the same task workflow as plain-text submissions."""

from __future__ import annotations

import time

from app.api.schemas import TaskStatus


def _wait(client, task_id: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/tasks/{task_id}").json()
        if body["status"] in (TaskStatus.COMPLETE, TaskStatus.FAILED):
            return body
        time.sleep(0.01)
    raise AssertionError(f"task {task_id} did not finish")


def test_pdf_upload_reaches_agents_and_synthesis(client, make_pdf, monkeypatch):
    prompts: list[str] = []
    monkeypatch.setattr(
        "app.agents.contract_review.call_llm",
        lambda prompt, **kwargs: (prompts.append(prompt), "Contract findings.")[1],
    )
    monkeypatch.setattr(
        "app.agents.risk_analysis.call_llm",
        lambda prompt, **kwargs: "Risk findings.",
    )
    monkeypatch.setattr(
        "app.orchestrator.graph.synthesize_outputs",
        lambda query, outputs, **kwargs: "Combined answer.",
    )

    content = make_pdf(
        ["This agreement has unlimited liability and indemnifies all losses."]
    )
    response = client.post(
        "/tasks/upload",
        files={"file": ("clause.pdf", content, "application/pdf")},
        data={"query": "Please review the attached document."},
    )
    assert response.status_code == 202
    task_id = response.json()["task_id"]

    body = _wait(client, task_id)
    assert body["status"] == "complete"
    assert body["output_data"]["final_answer"] == "Combined answer."

    trace = [
        entry["agent_id"]
        for entry in client.get(f"/logs/{task_id}").json()["logs"]
        if entry["event"] == "orchestrator.node_enter"
    ]
    assert trace[0] == "contract_review"  # routed from document text
    assert "risk_analysis" in trace

    # The extracted text was actually placed in the agents' prompt context.
    assert any(
        "ATTACHED DOCUMENT TEXT:" in prompt and "unlimited liability" in prompt
        for prompt in prompts
    )


def test_pdf_upload_defaults_to_a_review_question(client, make_pdf, mock_llm):
    response = client.post(
        "/tasks/upload",
        files={"file": ("nda.pdf", make_pdf(["Confidential NDA clause"]), "application/pdf")},
    )
    assert response.status_code == 202
    body = _wait(client, response.json()["task_id"])
    assert body["status"] == "complete"
    assert body["output_data"]["contract_review"]["query"].startswith(
        "Review the attached document"
    )


def test_invalid_pdf_upload_returns_clear_400(client):
    response = client.post(
        "/tasks/upload",
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert response.status_code == 400
    assert "not a PDF" in response.json()["detail"]


def test_pdf_upload_appends_pasted_text_and_reports_document(client, make_pdf, monkeypatch):
    prompts: list[str] = []
    monkeypatch.setattr(
        "app.agents.contract_review.call_llm",
        lambda prompt, **kwargs: (prompts.append(prompt), "Contract findings.")[1],
    )
    monkeypatch.setattr(
        "app.agents.risk_analysis.call_llm",
        lambda prompt, **kwargs: "Risk findings.",
    )
    monkeypatch.setattr(
        "app.orchestrator.graph.synthesize_outputs",
        lambda query, outputs, **kwargs: "Combined answer.",
    )

    pasted = "The supplier has unlimited liability for all losses."
    response = client.post(
        "/tasks/upload",
        files={"file": ("clause.pdf", make_pdf(["Confidential agreement clause"]), "application/pdf")},
        data={"query": "Review both sources", "document_text": pasted},
    )
    assert response.status_code == 202
    info = response.json()["document"]
    assert info["sources"] == ["pdf", "paste"]
    assert info["pasted_text_chars"] == len(pasted)
    assert info["char_count"] > info["pasted_text_chars"]

    body = _wait(client, response.json()["task_id"])
    assert body["status"] == "complete"
    assert any(
        "ATTACHED DOCUMENT TEXT:" in prompt
        and "Confidential agreement clause" in prompt
        and "PASTED DOCUMENT TEXT:" in prompt
        and "unlimited liability" in prompt
        for prompt in prompts
    )


def test_pasted_document_text_via_json_reaches_agents(client, monkeypatch):
    prompts: list[str] = []
    monkeypatch.setattr(
        "app.agents.contract_review.call_llm",
        lambda prompt, **kwargs: (prompts.append(prompt), "Contract findings.")[1],
    )
    monkeypatch.setattr(
        "app.agents.risk_analysis.call_llm",
        lambda prompt, **kwargs: "Risk findings.",
    )
    monkeypatch.setattr(
        "app.orchestrator.graph.synthesize_outputs",
        lambda query, outputs, **kwargs: "Combined answer.",
    )

    pasted = "This agreement has unlimited liability and indemnifies all losses."
    response = client.post(
        "/tasks",
        json={
            "input_data": {
                "query": "Review the pasted text",
                "document_text": pasted,
                "document": {
                    "filename": "pasted text",
                    "source": "paste",
                    "char_count": len(pasted),
                },
            }
        },
    )
    assert response.status_code == 202
    assert response.json()["document"]["source"] == "paste"

    body = _wait(client, response.json()["task_id"])
    assert body["status"] == "complete"
    assert any(
        "ATTACHED DOCUMENT TEXT:" in prompt and "unlimited liability" in prompt
        for prompt in prompts
    )
