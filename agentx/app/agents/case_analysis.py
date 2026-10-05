"""Case analysis agent: fact-focused agent for legal questions and precedents."""

from __future__ import annotations

from typing import Any

from app.agents.base import LegalAgent
from app.api.schemas import AgentResponse
from app.core.logging import log_event
from app.llm.client import FALLBACK_PREFIX, call_llm

SYSTEM_PROMPT = (
    "You are a case analysis specialist. Summarise relevant facts, identify the "
    "legal issues and point to applicable precedents or principles. Be concise "
    "and state assumptions explicitly. This is not legal advice."
)


class CaseAnalysisAgent(LegalAgent):
    description = "Analyses legal questions, facts and precedent-based arguments"

    def process_input(self, context: dict[str, Any]) -> AgentResponse:
        query = self.query(context)
        conversation_id = self.conversation_id(context)
        task_id = self.task_id(context)

        prior = self.format_prior_context(
            self._load_memory(conversation_id) + self._shared_context(conversation_id)
        )
        system, prompt = self.build_prompt(
            system_prompt=SYSTEM_PROMPT,
            task="TASK: Analyse the following legal case/question.",
            prior=prior,
            query=query,
            instructions="Respond with Facts, Issues, Precedents and Conclusion.",
            context=context,
            request_label="QUESTION:",
        )
        log_event("agent.call", task_id=task_id, agent_id=self.agent_id, query=query[:120])
        analysis = call_llm(
            prompt,
            system=system,
            temperature=0.2,
            max_tokens=1024,
        )

        output = {
            "agent": self.agent_id,
            "query": query,
            "analysis": analysis,
            "needs_risk_analysis": False,
            "used_prior_context": bool(prior and prior != "None."),
            "conversation_id": conversation_id,
        }
        self._save_memory(
            conversation_id,
            {"task_id": task_id, "agent_id": self.agent_id, "output_data": output},
        )
        errors = (
            ["LLM unavailable; returned deterministic fallback analysis"]
            if analysis.startswith(FALLBACK_PREFIX)
            else []
        )
        return self.response(context, output, errors=errors)
