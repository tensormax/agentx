"""Stage 3: single-agent behaviour, memory recall and LLM fallback."""

from __future__ import annotations

import pytest

from app.agents.case_analysis import CaseAnalysisAgent
from app.agents.contract_review import ContractReviewAgent
from app.agents.registry import AgentManager
from app.agents.risk_analysis import RiskAnalysisAgent
from app.core.exceptions import AgentNotFoundError
from app.llm.client import FALLBACK_PREFIX
from app.memory.backends.in_memory import InMemoryStore


def test_process_input_returns_well_formed_response(manager, mock_llm):
    agent = manager.get_agent("contract_review")
    response = agent.process_input(
        {"task_id": "t-1", "query": "Analyze contract X for risks"}
    )

    assert response.task_id == "t-1"
    assert response.status == "complete"
    assert response.errors == []
    assert response.output_data["agent"] == "contract_review"
    assert response.output_data["analysis"].startswith("Mocked legal analysis")
    assert response.output_data["needs_risk_analysis"] is True


@pytest.mark.parametrize("agent_id", ["contract_review", "case_analysis", "risk_analysis"])
def test_every_agent_returns_response_and_recalls_prior_context(
    manager, mock_llm, agent_id
):
    agent = manager.get_agent(agent_id)
    context = {
        "task_id": f"t-{agent_id}",
        "conversation_id": f"c-{agent_id}",
        "query": "Review clause 4",
    }

    first = agent.process_input(context)
    second = agent.process_input(context)

    assert first.task_id == context["task_id"]
    assert first.status == "complete"
    assert first.errors == []
    assert first.output_data["agent"] == agent_id
    assert first.output_data["used_prior_context"] is False
    assert second.output_data["used_prior_context"] is True
    assert len(agent._load_memory(context["conversation_id"])) == 2


@pytest.mark.parametrize("term", ["indemnify", "liability"])
def test_contract_review_flags_high_risk_terms(manager, mock_llm, term):
    agent: ContractReviewAgent = manager.get_agent("contract_review")
    response = agent.process_input(
        {"task_id": "t-risk-term", "query": f"Review the clause covering {term}"}
    )

    assert response.output_data["needs_risk_analysis"] is True
    assert term in response.output_data["high_risk_indicators"]


def test_fallback_is_reported_not_crashing(manager, monkeypatch):
    agent: ContractReviewAgent = manager.get_agent("contract_review")
    monkeypatch.setattr(
        "app.agents.contract_review.call_llm", lambda *a, **k: FALLBACK_PREFIX + " retry later"
    )

    response = agent.process_input({"task_id": "t-3", "query": "Review this NDA"})

    assert response.status == "complete"
    assert response.output_data["analysis"].startswith(FALLBACK_PREFIX)
    assert len(response.errors) == 1


def test_build_prompt_renders_system_and_human_messages(manager):
    agent = manager.get_agent("contract_review")
    system, prompt = agent.build_prompt(
        system_prompt="SYSTEM INSTRUCTIONS",
        task="TASK: Review.",
        prior="None.",
        query="Check clause 4",
        instructions="Give findings.",
        context={"document_text": "Indemnity clause"},
    )

    assert system == "SYSTEM INSTRUCTIONS"
    assert prompt.startswith("TASK: Review.")
    assert "PRIOR FINDINGS:\nNone." in prompt
    assert "ATTACHED DOCUMENT TEXT:\nIndemnity clause" in prompt
    assert "REQUEST:\nCheck clause 4" in prompt
    assert prompt.endswith("Give findings.")


def test_llm_client_degrades_when_api_raises(monkeypatch):
    from app.config import Settings
    from app.llm import client as llm_client

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(OPENROUTER_API_KEY="test-key", LOG_LEVEL="WARNING"),
    )

    def boom(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(llm_client, "_create_completion", boom)
    result = llm_client.call_llm("hello")
    assert result.startswith(FALLBACK_PREFIX)


def test_registry_lists_and_rejects_unknown_agent():
    store = InMemoryStore()
    manager = AgentManager()
    for agent_cls in (ContractReviewAgent, CaseAnalysisAgent, RiskAnalysisAgent):
        agent = agent_cls(agent_cls.__name__.lower().replace("agent", ""), store)
        manager.register_agent(agent.agent_id, agent)

    assert len(manager.list_agents()) == 3
    assert manager.has_agent("contractreview")
    try:
        manager.get_agent("nonexistent")
    except AgentNotFoundError as exc:
        assert "nonexistent" in str(exc)
    else:
        raise AssertionError("get_agent should raise for unknown ids")
