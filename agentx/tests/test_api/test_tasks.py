"""Stage 6 + 8: health, registry, task polling, logs, auth and concurrency."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from app.api.schemas import TaskStatus
from app.core.logging import get_task_log_store


def _wait_for_completion(client, task_id: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/tasks/{task_id}").json()
        if body["status"] in (
            TaskStatus.COMPLETE,
            TaskStatus.FAILED,
            TaskStatus.TIMEOUT,
        ):
            return body
        time.sleep(0.01)
    raise AssertionError(f"Task {task_id} did not complete in {timeout}s")


def test_health_and_agent_registry(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    agents = client.get("/agents")

    assert agents.status_code == 200
    assert {a["agent_id"] for a in agents.json()} == {
        "contract_review",
        "case_analysis",
        "risk_analysis",
    }


def test_health_reports_redis_connectivity(client, monkeypatch):
    from app.main import app

    class BrokenRedis:
        def ping(self):
            raise RuntimeError("connection refused")

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: SimpleNamespace(ENV="test", MEMORY_BACKEND="redis"),
    )
    monkeypatch.setattr(app.state, "memory_store", BrokenRedis())

    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["memory_backend"] == "redis"
    assert body["memory_status"].startswith("unavailable")


def test_submit_poll_and_read_handoff_logs(client):
    submitted = client.post(
        "/tasks",
        json={"task_id": "api-1", "input_data": {"query": "Analyze contract X for risks"}},
    )
    assert submitted.status_code == 202
    task_id = submitted.json()["task_id"]
    assert submitted.json()["status"] == TaskStatus.RECEIVED

    result = _wait_for_completion(client, task_id)
    assert result["status"] == TaskStatus.COMPLETE
    assert {"contract_review", "risk_analysis", "final_answer"} <= set(result["output_data"])

    logs = client.get(f"/logs/{task_id}").json()["logs"]
    events = [(entry["event"], entry["agent_id"]) for entry in logs]
    assert ("orchestrator.node_enter", "contract_review") in events
    assert ("orchestrator.node_enter", "risk_analysis") in events
    assert any(event == "task.completed" for event, _ in events)


def test_unknown_task_and_invalid_payload(client):
    assert client.get("/tasks/does-not-exist").status_code == 404
    bad = client.post("/tasks", json={"input_data": "not-an-object"})
    assert bad.status_code == 400
    assert bad.json()["error"] == "ValidationError"


def test_auth_requires_configured_token(client, monkeypatch):
    class DummySettings:
        API_AUTH_TOKEN = "s3cret"

    monkeypatch.setattr("app.core.security.get_settings", lambda: DummySettings())
    assert client.get("/agents").status_code == 401
    assert client.get("/agents", headers={"X-API-Key": "s3cret"}).status_code == 200
    assert (
        client.get("/agents", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    )
    assert client.get("/health").status_code == 200


def test_several_concurrent_requests_remain_stable(client):
    def submit(_: int):
        return client.post(
            "/tasks",
            json={"input_data": {"query": "Explain the case precedent"}},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(submit, range(4)))

    assert all(response.status_code == 202 for response in responses)
    task_ids = [response.json()["task_id"] for response in responses]
    assert len(set(task_ids)) == 4
    for task_id in task_ids:
        assert _wait_for_completion(client, task_id)["status"] == TaskStatus.COMPLETE
        assert get_task_log_store().list(task_id)


def test_register_target_and_remove_agent_without_downtime(client, caplog):
    with caplog.at_level(logging.INFO, logger="agentx"):
        registered = client.post(
            "/agents",
            json={
                "agent_id": "contract_review_copy",
                "agent_type": "contract_review",
                "description": "Dynamically registered reviewer",
            },
        )
    assert registered.status_code == 201
    assert registered.json() == {
        "agent_id": "contract_review_copy",
        "description": "Dynamically registered reviewer",
    }
    assert "agent.registered" in caplog.text

    agent_ids = {agent["agent_id"] for agent in client.get("/agents").json()}
    assert "contract_review_copy" in agent_ids

    targeted = client.post(
        "/tasks",
        json={
            "task_id": "api-targeted",
            "metadata": {"agent_id": "contract_review_copy"},
            "input_data": {"query": "Review the contract terms"},
        },
    )
    assert targeted.status_code == 202
    result = _wait_for_completion(client, targeted.json()["task_id"])
    assert result["status"] == TaskStatus.COMPLETE
    assert set(result["output_data"]) == {"contract_review_copy", "final_answer"}
    assert result["output_data"]["contract_review_copy"]["agent"] == "contract_review_copy"

    with caplog.at_level(logging.INFO, logger="agentx"):
        deleted = client.delete("/agents/contract_review_copy")
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert "agent.unregistered" in caplog.text
    assert "contract_review_copy" not in {
        agent["agent_id"] for agent in client.get("/agents").json()
    }

    # The graph was rebuilt, so subsequent tasks still route and complete.
    later = client.post(
        "/tasks",
        json={
            "task_id": "api-after-delete",
            "input_data": {"query": "Summarise the case precedent"},
        },
    )
    assert later.status_code == 202
    later_result = _wait_for_completion(client, later.json()["task_id"])
    assert later_result["status"] == TaskStatus.COMPLETE
    assert "case_analysis" in later_result["output_data"]


def test_agent_delete_rejects_unknown_and_last_agent(client):
    assert client.delete("/agents/does-not-exist").status_code == 404

    for agent_id in ("contract_review", "case_analysis"):
        assert client.delete(f"/agents/{agent_id}").status_code == 204

    conflict = client.delete("/agents/risk_analysis")
    assert conflict.status_code == 409
    assert [agent["agent_id"] for agent in client.get("/agents").json()] == [
        "risk_analysis"
    ]
