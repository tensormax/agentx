"""Explainable, content-based routing for the workflow graph.

Stage 5 used a fixed first agent; Stage 7 replaces it with keyword-based
classification plus a conditional hand-off driven by agent findings.
"""

from __future__ import annotations

from langgraph.graph import END

from app.orchestrator.state import AgentState

KEYWORD_ROUTES: dict[str, tuple[str, ...]] = {
    "contract_review": ("contract", "agreement", "clause", "nda", "review the contract"),
    "case_analysis": ("case", "precedent", "litigation", "plaintiff", "defendant", "court"),
    "risk_analysis": ("risk", "liability", "exposure", "indemnity"),
}

# A contract request should always start with contract review, even if it also
# mentions several risk terms; risk analysis is then reached by delegation.
CONTRACT_PRIORITY = {"contract": 4, "agreement": 4, "clause": 3, "nda": 3, "review the contract": 4}

DEFAULT_AGENT = "contract_review"


def classify_query(query: str) -> str:
    """Pick the first agent from simple, explainable content signals."""

    return _classify_text(query or "")


def classify_context(query: str, document_text: str = "") -> str:
    """Classify a request that may also carry text from an uploaded document."""

    # The user's question leads; the document supplies cues when the question is
    # generic (e.g. "review the attached file").
    return _classify_text(f"{query or ''}\n{document_text or ''}")


def _classify_text(text: str) -> str:
    text = text.lower()
    scores = {
        agent: sum(
            CONTRACT_PRIORITY.get(keyword, 1) if agent == "contract_review" else 1
            for keyword in keywords
            if keyword in text
        )
        for agent, keywords in KEYWORD_ROUTES.items()
    }
    best = max(scores, key=lambda agent: scores[agent])
    return best if scores[best] > 0 else DEFAULT_AGENT


def _available_agents(state: AgentState) -> set[str]:
    """Agent ids present in the compiled graph for this run."""

    agents = state.get("available_agents")
    if agents is None:
        return set(KEYWORD_ROUTES)
    return {str(agent_id) for agent_id in agents}


def select_next_agent(state: AgentState) -> str:
    """Return the next agent id, or LangGraph's ``END`` when work is done."""

    available = _available_agents(state)
    if not available:
        return END

    visited = list(state.get("visited") or [])
    context = state.get("context") or {}
    target = context.get("target_agent")

    if not visited:
        # A registered agent can be targeted explicitly with
        # metadata.agent_id or input_data.agent_id.
        if isinstance(target, str) and target in available:
            return target
        choice = classify_context(
            str(context.get("query", "")),
            str(context.get("document_text", ""))[:4000],
        )
        return choice if choice in available else sorted(available)[0]

    # A targeted task runs only the requested agent.
    if target:
        return END

    # An earlier agent flagged exposure that deserves a specialist pass.
    if (
        context.get("needs_risk_analysis")
        and "risk_analysis" in available
        and "risk_analysis" not in visited
    ):
        return "risk_analysis"

    return END
