# Stage 8 — Logging, Error Handling, Security & Testing

## Goal
Harden what already works end to end. Nothing new functionally — this stage makes the system traceable, resilient, and demo/production-safe, matching the NFRs and Reliability & Security section of the HLD.

## Files to create
```
app/core/logging.py
app/core/exceptions.py
app/core/security.py
tests/test_api/test_tasks.py
tests/test_agents/test_contract_review.py
tests/test_orchestrator/test_graph.py
docker/Dockerfile
docker/docker-compose.yml
app/models/db_models.py   (only if moving tasks/logs to Postgres)
```

## What to build
- `logging.py`: structured logging (JSON logs recommended) — log every orchestrator node transition and agent call with `task_id`, `agent_id`, timestamp. Replace Stage 6's ad-hoc log list so `TaskRunner.get_logs()` reads from this.
- `exceptions.py`: custom exception classes (`AgentProcessingError`, `MemoryStoreUnavailable`, `LLMTimeoutError`) + FastAPI exception handlers mapping them to the HTTP codes from the LLD's error-handling table (400 for invalid requests, fallback responses for agent/OpenRouter failures).
- `security.py`: API key or bearer-token auth dependency for all routes, plus basic rate limiting (e.g. `slowapi`).
- Retry/backoff already stubbed in `llm/client.py` (Stage 3) — confirm it's exercised by tests here.
- Tests: cover the three levels independently — a single agent's `process_input()`, the orchestrator's routing decision, and the full API round-trip (can mock the LLM call to avoid real API costs in CI).
- `docker/`: containerize the app; `docker-compose.yml` adds Redis/Postgres as optional services if you've moved off the in-memory store.

## Agent behavior at this stage
Unchanged — this stage wraps existing agent behavior in observability and failure handling, it doesn't add new agent logic.

## Definition of done
- Killing the LLM connection mid-request produces a fallback response, not a 500.
- Every task's full agent trace is retrievable and readable from logs.
- `docker compose up` runs the whole stack from a clean clone.
- Test suite passes and covers the three "Success Criteria" from the PRD: multi-agent workflows complete end-to-end, memory/context awareness is demonstrated, API stays stable under a few concurrent requests.
