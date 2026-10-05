"""Risk analysis agent: second hop in a delegated contract workflow."""

from __future__ import annotations

import re
from typing import Any

from app.agents.base import LegalAgent
from app.api.schemas import AgentResponse
from app.core.logging import log_event
from app.llm.client import FALLBACK_PREFIX, call_llm

SYSTEM_PROMPT = (
    "You are a legal risk analyst. Using the prior contract/case findings, rate "
    "exposure (low/medium/high), list concrete risk drivers and give mitigation "
    "steps. Never invent facts not present in the provided context. "
    "This is not legal advice."
)

SEVERITY_PATTERN = re.compile(
    r"\b(unlimited|indemnif\w*|penalt\w*|breach|liquidated|sole discretion)\b",
    re.IGNORECASE,
)


class RiskAnalysisAgent(LegalAgent):
    description = "Assesses exposure and mitigation using earlier agents' findings"

    def process_input(self, context: dict[str, Any]) -> AgentResponse:
        query = self.query(context)
        conversation_id = self.conversation_id(context)
        task_id = self.task_id(context)

        shared = self._shared_context(conversation_id)
        prior = self.format_prior_context(self._load_memory(conversation_id) + shared)
        system, prompt = self.build_prompt(
            system_prompt=SYSTEM_PROMPT,
            task="TASK: Assess legal risk using the prior findings below.",
            prior=prior,
            query=query,
            instructions="Respond with Risk Level, Key Drivers and Mitigation.",
            context=context,
            request_label="ORIGINAL REQUEST:",
        )
        log_event("agent.call", task_id=task_id, agent_id=self.agent_id, query=query[:120])
        analysis = call_llm(
            prompt,
            system=system,
            temperature=0.1,
            max_tokens=1024,
        )

        searched = f"{query}\n{self.document_text(context)}"
        drivers = sorted({m.group(0).lower() for m in SEVERITY_PATTERN.finditer(searched)})
        prior_flags = any(
            isinstance(record.data.get("output_data"), dict)
            and record.data["output_data"].get("needs_risk_analysis")
            for record in shared
        )
        risk_level = "high" if drivers or prior_flags else "medium"
        output = {
            "agent": self.agent_id,
            "query": query,
            "analysis": analysis,
            "risk_level": risk_level,
            "risk_drivers": drivers,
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
