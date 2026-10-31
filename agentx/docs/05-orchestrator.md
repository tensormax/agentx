# Stage 5 — Orchestrator (LangGraph)

## Goal
This is the centerpiece: wire LangGraph to route a task through one agent, end to end, still without the API layer. Get the graph mechanics right before adding HTTP on top.

## Files to create
```
app/orchestrator/state.py
app/orchestrator/graph.py
app/orchestrator/router.py
```

## What to build
- `state.py`: `AgentState` as a `TypedDict` (LangGraph works best with these) — `task_id`, `context`, `history`, `current_agent`, `status`, `final_output`. Mirrors the LLD's `AgentState` model.
- `router.py`: `select_next_agent(state) -> str` — for now, a simple rule (e.g. always route to `contract_review` first). This is the seed of your task-decomposition logic; keep it trivial until Stage 7.
- `graph.py`: build the LangGraph `StateGraph`:
  - one node per agent (wraps `AgentManager.get_agent(x).process_input()`)
  - a conditional edge using `select_next_agent` to decide routing
  - an end condition (`state.is_complete()` equivalent) that terminates the loop and sets `final_output`
  - compile it into a runnable `run_workflow(task_request) -> AgentResponse`

## Agent behavior at this stage
The orchestrator calls into agents from Stage 3–4 via the registry — agents themselves don't change. What's new is the *loop*: `run_workflow()` drives `select_next_agent → agent.process_input → state.update → memory save` until the state says it's done, per the LLD pseudocode.

## Definition of done
- `run_workflow({"query": "Analyze contract X for risks"})` called directly in a script returns a final `AgentResponse`, having gone through the graph (verify with a print/log at each node).
- Swapping `select_next_agent`'s rule changes which agent handles the task, without touching `graph.py`.
- State correctly persists to `MemoryStore` after each node, so a crash mid-workflow doesn't lose prior agent output.
