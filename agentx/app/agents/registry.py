"""Dict-backed lookup layer between agents and the orchestrator."""

from __future__ import annotations

from app.agents.base import LegalAgent
from app.core.exceptions import AgentNotFoundError
from app.core.logging import get_logger

logger = get_logger("agents.registry")


class AgentManager:
    """Minimal registry; the extension point for adding/removing agents."""

    def __init__(self) -> None:
        self._agents: dict[str, LegalAgent] = {}

    def register_agent(self, agent_id: str, agent: LegalAgent) -> None:
        if not isinstance(agent, LegalAgent):
            raise TypeError("agent must be a LegalAgent instance")
        self._agents[agent_id] = agent
        logger.info("agent registered", extra={"agent_id": agent_id})

    def get_agent(self, agent_id: str) -> LegalAgent:
        try:
            return self._agents[agent_id]
        except KeyError as exc:
            raise AgentNotFoundError(
                f"Agent {agent_id!r} is not registered. "
                f"Available: {sorted(self._agents)}"
            ) from exc

    def unregister_agent(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            raise AgentNotFoundError(f"Agent {agent_id!r} is not registered")
        del self._agents[agent_id]
        logger.info("agent unregistered", extra={"agent_id": agent_id})

    def list_agents(self) -> list[str]:
        return sorted(self._agents)

    def has_agent(self, agent_id: str) -> bool:
        return agent_id in self._agents
