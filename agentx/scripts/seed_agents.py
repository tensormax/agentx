"""Register the three built-in agents around one shared memory store."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.case_analysis import CaseAnalysisAgent
from app.agents.contract_review import ContractReviewAgent
from app.agents.registry import AgentManager
from app.agents.risk_analysis import RiskAnalysisAgent
from app.memory.store import MemoryStore, create_memory_store

AGENT_TYPES = {
    "contract_review": ContractReviewAgent,
    "case_analysis": CaseAnalysisAgent,
    "risk_analysis": RiskAnalysisAgent,
}


def seed_agents(
    memory_store: MemoryStore | None = None,
    manager: AgentManager | None = None,
) -> AgentManager:
    """Create (or reuse) a manager with all built-in agents registered."""

    store = memory_store or create_memory_store()
    registry = manager or AgentManager()
    for agent_id, agent_cls in AGENT_TYPES.items():
        if not registry.has_agent(agent_id):
            registry.register_agent(agent_id, agent_cls(agent_id, store))
    return registry


if __name__ == "__main__":
    seeded = seed_agents()
    print("Registered agents:", ", ".join(seeded.list_agents()))
