# Stage 4 — Agent Manager / Registry

## Goal
Add a lookup layer between "an agent exists" and "the orchestrator can find it by name." Keep it dead simple — a dict-backed registry, not a plugin-loading system.

## Files to create
```
app/agents/registry.py
app/agents/case_analysis.py       (second agent, to prove the registry pattern)
app/agents/risk_analysis.py       (third agent, needed for Stage 7 delegation)
```

## What to build
- `registry.py`: `AgentManager` class with:
  - `register_agent(agent_id: str, agent: LegalAgent)`
  - `get_agent(agent_id: str) -> LegalAgent`
  - internal `self._agents: dict[str, LegalAgent]`
- Instantiate `CaseAnalysisAgent` and `RiskAnalysisAgent` following the same pattern as `ContractReviewAgent` from Stage 3 — different prompts, same base class.
- `scripts/seed_agents.py`: registers all three agents with a shared `MemoryStore` instance at startup. This is what `main.py` will call on app boot.

## Agent behavior at this stage
Agents don't yet know about each other. The registry just proves you can `get_agent("risk_analysis")` and get back a working instance — no delegation logic yet, that's Stage 7.

## Definition of done
- All three agents (contract_review, case_analysis, risk_analysis) register cleanly at startup.
- `AgentManager.get_agent("nonexistent")` raises a clear error (this maps to your FR4 "add/remove agents" requirement — the registry is the extension point).
- `GET /agents` (stub route, can reuse Stage 1's router) lists registered agent_ids by querying the registry.
