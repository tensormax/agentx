# Stage 7 — Multi-Agent Delegation

## Goal
This is where "multi-agent collaboration" actually happens — a single task passes through more than one agent, with the orchestrator making a routing decision based on content, not a fixed rule.

## Files to update
```
app/orchestrator/router.py     (real routing logic)
app/orchestrator/graph.py      (add delegation edges)
app/agents/base.py             (optional: add a `requests_delegation` flag)
```

## What to build
- `router.py`: replace the Stage 5 stub with real logic — e.g. `ContractReviewAgent` sets `state.context["needs_risk_analysis"] = True` when it detects high-risk clauses, and `select_next_agent` reads that flag to route to `RiskAnalysisAgent` next. Keep the decision rule simple and explainable (regex/keyword check or a lightweight LLM classification call) rather than over-engineering a planner.
- `graph.py`: add the conditional edge so the graph can go `contract_review → risk_analysis → END` instead of always terminating after one node.
- Each agent's `process_input()` should read prior agents' outputs from `state.context` (via `MemoryStore`) so the second agent has the first agent's findings, not a blank slate.

## Agent behavior at this stage
Agents now genuinely collaborate: one agent's output changes which agent runs next and what context that next agent sees. This is the pseudocode from the PRD's Example Workflow section, made real.

## Definition of done
- Submitting `"Analyze contract X for risks"` produces a trace showing `contract_review` running, then handing off to `risk_analysis`, with the final output synthesizing both.
- `GET /logs/{task_id}` shows the full agent hand-off sequence, not just one agent.
- A query that doesn't trigger delegation (e.g. a simple case-analysis question) still completes in a single hop — delegation is conditional, not forced.
