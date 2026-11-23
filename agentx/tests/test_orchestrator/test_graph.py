"""Stage 5 + 7: routing, delegation and state persistence."""

from __future__ import annotations

import time
from types import SimpleNamespace

from langgraph.graph import END

from app.agents.base import SHARED_CONTEXT_AGENT
from app.api.schemas import AgentResponse
from app.orchestrator import graph as graph_module
from app.memory.backends.in_memory import InMemoryStore
from app.orchestrator.graph import Orchestrator, run_workflow
from app.orchestrator.router import classify_query, select_next_agent


def test_router_classifies_and_delegates():
    assert classify_query("Analyze contract X for risks") == "contract_review"
    assert classify_query("Explain the precedent in Smith v Jones case") == "case_analysis"
    assert classify_query("What is our exposure?") == "risk_analysis"
    assert classify_query("hello") == "contract_review"
    # Contract cues outrank incidental risk keywords; delegation handles risk.
    assert (
        classify_query("Analyze contract X for risks: unlimited liability and indemnity")
        == "contract_review"
    )

    first = select_next_agent({"visited": [], "context": {"query": "review this contract"}})
    assert first == "contract_review"

    delegated = select_next_agent(
        {
            "visited": ["contract_review"],
            "context": {"needs_risk_analysis": True, "query": "contract with risks"},
        }
    )
    assert delegated == "risk_analysis"

    done = select_next_agent(
        {
            "visited": ["contract_review", "risk_analysis"],
            "context": {"needs_risk_analysis": True},
        }
    )
    assert done == END


def test_contract_query_delegates_to_risk_analysis(manager, memory_store, mock_llm):
    orch = Orchestrator(manager, memory_store)
    response = orch.run({"task_id": "g-1", "input_data": {"query": "Analyze contract X for risks"}})

    assert response.status == "complete"
    assert set(response.output_data) == {
        "contract_review",
        "risk_analysis",
        "final_answer",
    }
    assert response.output_data["final_answer"].startswith("Mocked synthesis")
    assert response.output_data["risk_analysis"]["risk_level"] in ("high", "medium")

    shared = memory_store.load_context(SHARED_CONTEXT_AGENT, "g-1")
    assert [record.data["agent_id"] for record in shared] == [
        "contract_review",
        "risk_analysis",
    ]
    # State persisted after each node, so the second agent saw the first output.
    assert shared[1].data["output_data"]["used_prior_context"] is True


def test_simple_case_query_completes_in_single_hop(manager, memory_store, mock_llm):
    response = run_workflow(
        {"task_id": "g-2", "input_data": {"query": "Summarise the case precedent"}},
        orchestrator=Orchestrator(manager, memory_store),
    )

    assert set(response.output_data) == {"case_analysis", "final_answer"}
    assert len(memory_store.load_context(SHARED_CONTEXT_AGENT, "g-2")) == 1


def test_in_memory_store_roundtrip():
    store = InMemoryStore()
    store.save_context("a", "c", {"analysis": "saved"})
    records = store.load_context("a", "c")
    assert len(records) == 1
    assert records[0].data["analysis"] == "saved"
    assert store.load_context("a", "other") == []


def test_router_targets_registered_agent_and_never_returns_unknown_agent():
    state = {
        "visited": [],
        "available_agents": ["contract_review", "custom_agent"],
        "context": {
            "query": "Explain the case precedent",
            "target_agent": "custom_agent",
        },
    }
    assert select_next_agent(state) == "custom_agent"

    state["context"]["target_agent"] = "removed_agent"
    assert select_next_agent(state) == "contract_review"

    only_custom = {
        "visited": [],
        "available_agents": ["custom_agent"],
        "context": {"query": "Analyze the contract"},
    }
    assert select_next_agent(only_custom) == "custom_agent"
    assert select_next_agent(
        {
            "visited": ["custom_agent"],
            "available_agents": ["custom_agent"],
            "context": {"target_agent": "custom_agent"},
        }
    ) == END


def test_timeout_returns_partial_output(manager, memory_store, mock_llm, monkeypatch):
    first_agent = manager.get_agent("contract_review")
    slow_agent = manager.get_agent("risk_analysis")
    original_slow = slow_agent.process_input

    def fast_process_input(context):
        return AgentResponse(
            task_id=str(context.get("task_id", "")),
            output_data={
                "agent": "contract_review",
                "analysis": "Fast first pass",
                "needs_risk_analysis": True,
            },
        )

    def slow_process_input(context):
        time.sleep(0.3)
        return original_slow(context)

    monkeypatch.setattr(first_agent, "process_input", fast_process_input)
    monkeypatch.setattr(slow_agent, "process_input", slow_process_input)
    monkeypatch.setattr(
        graph_module,
        "get_settings",
        lambda: SimpleNamespace(WORKFLOW_TIMEOUT_SECONDS=0.05),
    )

    response = Orchestrator(manager, memory_store).run(
        {"task_id": "g-timeout", "input_data": {"query": "Analyze contract X for risks"}}
    )

    assert response.status == "timeout"
    assert "contract_review" in response.output_data
    assert "risk_analysis" not in response.output_data
    assert response.output_data["final_answer"].startswith("Mocked synthesis")
    assert any("timed out" in error for error in response.errors)
