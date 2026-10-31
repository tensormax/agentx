# Stage 6 — API Integration (End-to-End Wiring)

## Goal
Connect Stage 1's stub API to Stage 5's real orchestrator. This is the first point where a client request actually produces a real agent-generated answer.

## Files to update
```
app/api/routes/tasks.py     (replace stub with real call)
app/api/routes/logs.py      (new)
app/services/task_runner.py (new — async execution + log querying)
app/main.py                 (call seed_agents.py on startup)
```

## What to build
- `main.py`: use FastAPI's `startup` event (or lifespan) to run `seed_agents.py`, building the shared `AgentManager` + `MemoryStore` once and storing them on `app.state`.
- `services/task_runner.py`: keeps route handlers thin. A `TaskRunner` class with:
  - `submit(task_request)` — registers the task (status `received`), runs `orchestrator.run_workflow()` in the background, returns the `task_id`
  - `get_status(task_id)` — returns status/result (simple in-memory dict at this stage)
  - `get_logs(task_id)` — returns log entries for that task (simple in-memory list for now; real logging comes in Stage 8)
  Build one instance at startup and store it on `app.state`.
- `tasks.py`:
  - `POST /tasks`: validate `TaskRequest`, call `task_runner.submit()`, return the `task_id` immediately (polling pattern from the PRD).
  - `GET /tasks/{id}`: call `task_runner.get_status()`.
- `logs.py`: `GET /logs/{task_id}` — call `task_runner.get_logs()`.

## Agent behavior at this stage
No new agent logic. This stage is purely integration — proving the chain `Client → API → Orchestrator → Agent → Memory → API → Client` works as one path, matching the LLD's component interaction sequence exactly.

## Definition of done
- `POST /tasks` with a real legal query returns a task_id you can poll (routes hold no orchestration logic — it all lives in `task_runner.py`).
- `GET /tasks/{id}` reflects `status` transitions (received → processing → complete).
- `GET /logs/{task_id}` returns something non-empty for a completed task.
- This is your first genuinely demoable milestone — screenshot-worthy for the PRD's "Core Framework" deliverable.
