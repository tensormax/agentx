# Stage 1 — Core Skeleton & Config

## Goal
Get a running FastAPI app before touching agents, memory, or LangGraph. Nothing "smart" yet — just plumbing.

## Files to create
Scaffold the **entire folder tree** from the README up front, with empty `__init__.py` files in every package (`api`, `api/routes`, `orchestrator`, `agents`, `memory`, `memory/backends`, `llm`, `services`, `core`, `models`) so imports never break in later stages. Then fill in only these:
```
app/main.py
app/config.py
app/api/routes/tasks.py
app/api/schemas.py
.env.example
pyproject.toml (or requirements.txt)
```

## What to build
- `config.py`: pydantic `Settings` class reading `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL` (defaults to `https://openrouter.ai/api/v1`), `OPENROUTER_MODEL`, `ENV`, `MEMORY_BACKEND` from `.env`.
- `main.py`: FastAPI app instance, mounts the `tasks` router, adds a `/health` endpoint.
- `api/schemas.py`: `TaskRequest` (task_id, input_data, metadata) and `TaskResponse` (task_id, status, output_data) as pydantic models — match the LLD's data structure section.
- `api/routes/tasks.py`: `POST /tasks` that just echoes back a stub response with a generated `task_id` and `status="received"`. No orchestrator call yet.

## Agent behavior at this stage
None. No agent code exists yet — this stage is deliberately agent-free so you can verify the API contract in isolation.

## Definition of done
- `uvicorn app.main:app --reload` runs.
- `POST /tasks` with a sample legal query returns a stub JSON response with a task_id.
- `.env.example` documents every config var you'll need later (even ones not used yet), so Stage 2+ don't require guessing.
