"""Contract review agent: first concrete agent and delegation trigger."""

from __future__ import annotations

import re
from typing import Any

from app.agents.base import LegalAgent
from app.api.schemas import AgentResponse
from app.core.logging import log_event
from app.llm.client import FALLBACK_PREFIX, call_llm

SYSTEM_PROMPT = (
    "You are a meticulous contract review specialist. Identify key obligations, "
    "ambiguous clauses and potential liabilities. Return a concise structured "
    "answer with headings for Findings, Risks and Recommendations. "
    "You are not a substitute for qualified legal advice."
)

HIGH_RISK_PATTERN = re.compile(
    r"\b(risk|risks|risky|liabilit\w*|indemnif\w*|penalt\w*|unlimited|"
    r"breach|termination|confidential)\b",
    re.IGNORECASE,
)


class ContractReviewAgent(LegalAgent):
    description = "Reviews contracts for obligations, ambiguities and risky clauses"

    def process_input(self, context: dict[str, Any]) -> AgentResponse:
        query = self.query(context)
        conversation_id = self.conversation_id(context)
        task_id = self.task_id(context)

        own_memory = self._load_memory(conversation_id)
        shared_memory = self._shared_context(conversation_id)
        prior = self.format_prior_context(own_memory + shared_memory)

        system, prompt = self.build_prompt(
            system_prompt=SYSTEM_PROMPT,
            task="TASK: Review the following contract-related request.",
            prior=prior,
            query=query,
            instructions="Provide Findings, Risks and Recommendations.",
            context=context,
        )
        log_event("agent.call", task_id=task_id, agent_id=self.agent_id, query=query[:120])
        analysis = call_llm(
            prompt,
            system=system,
            temperature=0.1,
            max_tokens=1024,
        )

        searched = f"{query}\n{self.document_text(context)}"
        indicators = sorted({m.group(0).lower() for m in HIGH_RISK_PATTERN.finditer(searched)})
        output = {
            "agent": self.agent_id,
            "query": query,
            "analysis": analysis,
            "high_risk_indicators": indicators,
            "needs_risk_analysis": bool(indicators),
            "used_prior_context": bool(own_memory or shared_memory),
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
