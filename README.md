# AgentX — Multi-Agent Collaboration Framework

Specialised legal AI agents collaborating through dynamic, context-aware
workflows. Built with **Python 3.12, FastAPI, LangGraph, LangChain, and
OpenRouter** (an OpenAI-compatible API).

> Educational demo only — outputs are not legal advice.

## Quick start

Run these commands from the repository root. All application code lives in
`agentx/`.

```bash
cd agentx
python -m venv .venv

# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # PowerShell: Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open:

- API docs: <http://localhost:8000/docs>
- Next.js workspace: <http://localhost:8000/>
- Legacy zero-build demo: <http://localhost:8000/ui/>
- Health: <http://localhost:8000/health>

With both OpenRouter keys empty, the app runs in **offline fallback mode**:
agents return deterministic placeholder analysis instead of calling the network.
The test suite always runs in this mode.

## Layout

```text
.
├── README.md
├── LICENSE
└── agentx/
    ├── app/
    │   ├── main.py                  FastAPI entrypoint, lifespan, /health, UI mounts
    │   ├── config.py                Pydantic settings from .env
    │   ├── api/
    │   │   ├── routes/
    │   │   │   ├── tasks.py         POST /tasks, POST /tasks/upload, GET /tasks/{id}
    │   │   │   ├── agents.py        GET/POST/DELETE /agents
    │   │   │   ├── logs.py          GET /logs/{task_id}
    │   │   │   └── conversations.py Postgres-backed /conversations routes
    │   │   └── schemas.py           Shared Pydantic request/response models
    │   ├── agents/
    │   │   ├── base.py              LegalAgent base class, prompt and memory helpers
    │   │   ├── contract_review.py
    │   │   ├── case_analysis.py
    │   │   ├── risk_analysis.py
    │   │   └── registry.py          AgentManager used by the orchestrator
    │   ├── orchestrator/
    │   │   ├── graph.py             LangGraph StateGraph, timeout, atomic rebuild
    │   │   ├── router.py            Target-agent and keyword routing
    │   │   ├── state.py             AgentState TypedDict
    │   │   └── synthesis.py         Final answer synthesis + offline fallback
    │   ├── memory/
    │   │   ├── store.py             MemoryStore interface + backend factory
    │   │   └── backends/            in-memory, Redis, Postgres/FAISS stubs
    │   ├── llm/client.py            OpenRouter client, retry, fallback key
    │   ├── ingestion/pdf.py         In-memory PDF text extraction
    │   ├── services/
    │   │   ├── task_runner.py       Async submission, polling, task logs
    │   │   └── history_service.py   Optional Postgres chat history
    │   ├── db/models.py             Conversation/Message SQLAlchemy models
    │   ├── models/db_models.py      Optional future task/log persistence models
    │   └── core/                    Logging, exceptions, auth/rate limiting
    ├── scripts/
    │   ├── seed_agents.py           Register the three built-in agents
    │   ├── demo.py                  Submit a query and print agent hand-offs
    │   └── test_memory.py           Memory-store smoke test
    ├── web/                         Legacy zero-build UI (HTML/CSS/JS)
    ├── frontend/                    Next.js static-export workspace
    ├── tests/                       Offline agent, API, memory and orchestrator tests
    ├── docs/                        Eight-stage build specification
    ├── docker/
    │   ├── Dockerfile               Multi-stage frontend + Python image
    │   └── docker-compose.yml       API, optional Redis, optional Postgres
    ├── requirements.txt             Pinned Python dependencies
    ├── pyproject.toml               Project metadata and matching dependencies
    ├── uv.lock
    └── .env.example
```

## Architecture

```mermaid
flowchart LR
    Client["Client / Next.js UI"] --> API["FastAPI REST API"]
    API --> Runner["TaskRunner\nbackground tasks"]
    Runner --> Orch["LangGraph Orchestrator"]
    Orch --> Agents["Contract / Case / Risk Agents"]
    Agents --> Memory["Memory Store\nin-memory or Redis"]
    Agents --> LLM["OpenRouter\nvia OpenAI-compatible SDK"]
    Orch --> Logs["Structured task logs"]
    API --> History["Postgres chat history\noptional"]
```

A task is accepted immediately (`202`), executed in a background thread so the
event loop stays responsive, and tracked by `task_id`. The orchestrator routes to
one specialist first, optionally hands off to risk analysis when the first agent
flags risk, persists each agent report under a shared workflow key, and finally
synthesises the reports into one `final_answer`. Each agent's system and human
prompts are assembled with LangChain's `ChatPromptTemplate`; the rendered text is
still sent through the traced `call_llm` wrapper, so retry and key fallback apply
to every agent unchanged.

## Spec compliance

The IDs below follow the requirement order used for this submission.

| ID | Requirement | Implemented by |
|---|---|---|
| FR1 | REST API for tasks, status, agents and logs | `app/api/routes/tasks.py`, `agents.py`, `logs.py`; Pydantic models in `app/api/schemas.py` |
| FR2 | LangGraph orchestrator and stateful workflow | `app/orchestrator/graph.py`, `state.py`, `router.py`, `synthesis.py` |
| FR3 | Specialised contract, case and risk agents | `app/agents/contract_review.py`, `case_analysis.py`, `risk_analysis.py` |
| FR4 | Add/remove agents without downtime | `POST /agents`, `DELETE /agents/{agent_id}`, atomic graph rebuild in `app/api/routes/agents.py` and `app/orchestrator/graph.py` |
| FR5 | Agent memory and prior-context recall | `app/memory/store.py`, `app/memory/backends/`, memory helpers in `app/agents/base.py` |
| FR6 | Logging and traceability | `app/core/logging.py`, orchestrator node events, `GET /logs/{task_id}` |
| FR7 | Concurrency | Background tasks + `asyncio.to_thread` in `app/services/task_runner.py`, thread-safe task/log stores, concurrent API tests |
| NFR1 | Authentication | `app/core/security.py`; set `API_AUTH_TOKEN`, then send `Authorization: Bearer <token>` or `X-API-Key: <token>` |
| NFR2 | Rate limiting | SlowAPI limiter in `app/core/security.py`, applied to `POST /tasks` and `POST /tasks/upload`; `RATE_LIMIT_PER_MINUTE` |
| NFR3 | Docker deployment | `docker/Dockerfile`, `docker/docker-compose.yml` |
| NFR4 | Open-source documentation and license | This README, `LICENSE`, `docs/`, `frontend/README.md` |
| NFR5 | Offline tests and resilient fallbacks | `tests/conftest.py`, `pytest`, deterministic LLM fallback, optional history/Redis health reporting |

## API

All `/tasks`, `/agents`, `/logs` and `/conversations` routes require the
configured auth token when `API_AUTH_TOKEN` is non-empty. `/health`, `/docs`,
`/redoc`, `/openapi.json`, `/` and `/ui/` stay open.

```bash
# If API_AUTH_TOKEN is set, add one of these headers to API calls:
-H "Authorization: Bearer $AGENTX_TOKEN"
-H "X-API-Key: $AGENTX_TOKEN"
```

### Endpoints

| Method | Path | Purpose | Notes |
|---|---|---|---|
| `GET` | `/health` | Liveness plus memory/history/tracing status | No auth |
| `GET` | `/docs` | Swagger UI | No auth |
| `GET` | `/redoc` | ReDoc UI | No auth |
| `GET` | `/openapi.json` | OpenAPI schema | No auth |
| `GET` | `/` | Next.js workspace when `frontend/out` exists; otherwise redirects to `/ui/` | No auth |
| `GET` | `/ui/` | Legacy zero-build demo | No auth |
| `POST` | `/tasks` | Submit a JSON task; returns `202` with `task_id` | Rate limited |
| `POST` | `/tasks/upload` | Submit a PDF plus optional `query`/`document_text`; returns `202` | Rate limited, max 10 MiB |
| `GET` | `/tasks/{task_id}` | Poll status and output | `404` for unknown ids |
| `GET` | `/logs/{task_id}` | Read structured agent hand-off logs | Unknown ids return an empty log list |
| `GET` | `/agents` | List registered agents | |
| `POST` | `/agents` | Register a new agent and rebuild the graph | `201`; `400` unknown type; `409` duplicate |
| `DELETE` | `/agents/{agent_id}` | Remove an agent and rebuild the graph | `204`; `404` unknown; `409` last agent |
| `POST` | `/conversations` | Create a chat conversation | `201`; `503` when history is disabled |
| `GET` | `/conversations?limit=20` | List conversations, newest first | `503` when history is disabled |
| `GET` | `/conversations/{conversation_id}/messages` | List messages for a conversation | `404` unknown; `503` when disabled |

Task status values are `received`, `processing`, `complete`, `failed` and
`timeout`. A timeout returns the output collected before the deadline plus an
error message.

### Submit and poll a task

```bash
curl -X POST http://localhost:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"input_data": {"query": "Analyze contract X for risks"}}'

curl http://localhost:8000/tasks/{task_id}
curl http://localhost:8000/logs/{task_id}
```

Example completed `output_data`:

```json
{
  "contract_review": {
    "agent": "contract_review",
    "analysis": "...",
    "needs_risk_analysis": true
  },
  "risk_analysis": {
    "agent": "risk_analysis",
    "analysis": "...",
    "risk_level": "high"
  },
  "final_answer": "One coherent answer combining both specialist reports ..."
}
```

### Target a registered agent

A task can run one specific registered agent by putting its id in
`metadata.agent_id` or `input_data.agent_id`. Unknown ids fall back to normal
keyword routing.

```bash
curl -X POST http://localhost:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"metadata": {"agent_id": "risk_analysis"}, "input_data": {"query": "Assess exposure"}}'
```

### Add and remove agents

```bash
curl -X POST http://localhost:8000/agents \
  -H 'Content-Type: application/json' \
  -d '{"agent_id": "risk_analysis_2", "agent_type": "risk_analysis", "description": "Second risk reviewer"}'

curl http://localhost:8000/agents

curl -X DELETE http://localhost:8000/agents/risk_analysis_2
```

The graph is rebuilt atomically after each change. Tasks already in flight keep
the graph captured when they were submitted; new tasks see the updated registry.
The last remaining agent cannot be removed.

### PDF upload

```bash
curl -X POST http://localhost:8000/tasks/upload \
  -F 'file=@contract.pdf;type=application/pdf' \
  -F 'query=Review this agreement for risks' \
  -F 'document_text=The supplier shall indemnify all losses.'
```

`app/ingestion/pdf.py` extracts text in memory with pypdf. Empty files, non-PDF
data, encrypted PDFs, files over 10 MiB, and image-only PDFs with no extractable
text return `400`.

### Chat history

Set `DATABASE_URL` to enable persistent conversations; an empty value disables
history while leaving task endpoints unchanged. On startup the app creates the
`conversations` and `messages` tables. If Postgres is unreachable,
`/health` reports history as disabled and conversation routes return `503`
instead of breaking task submission.

```bash
curl -X POST http://localhost:8000/conversations \
  -H 'Content-Type: application/json' -d '{}'

curl http://localhost:8000/conversations
curl http://localhost:8000/conversations/{conversation_id}/messages
```

Pass a top-level `conversation_id` to `POST /tasks` or `POST /tasks/upload` to
persist the user prompt, final answer and agent trace in that conversation.

## Configuration

All variables are documented in `.env.example`. Notable ones:

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | empty | Primary OpenRouter credential; empty = offline fallback |
| `OPENROUTER_FALLBACK_API_KEY` | empty | Used automatically if the primary key fails |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenAI-compatible endpoint |
| `OPENROUTER_MODEL` | `openai/gpt-4o-mini` | Any OpenRouter model id |
| `LLM_TIMEOUT_SECONDS` | `30` | Per-LLM-call timeout |
| `LLM_MAX_RETRIES` | `3` | Retry/backoff attempts |
| `WORKFLOW_TIMEOUT_SECONDS` | `120` | Stop between graph nodes and return partial output |
| `LANGSMITH_TRACING` | `false` | Opt-in LangSmith tracing |
| `LANGSMITH_API_KEY` | empty | LangSmith credential; never logged or returned |
| `LANGSMITH_AGENT_ID` | empty | Optional LangSmith agent destination |
| `LANGSMITH_AGENT_ENVIRONMENT` | empty | `local`, `development`, `staging`, or `production` |
| `MEMORY_BACKEND` | `in_memory` | `in_memory`, `redis` (implemented); `postgres`, `faiss` (stubs) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `DATABASE_URL` | empty locally | Postgres chat history; empty = disabled |
| `API_AUTH_TOKEN` | empty | Empty = open dev mode; set to require auth |
| `RATE_LIMIT_PER_MINUTE` | `120` | Per-client limit on task submissions |
| `LOG_LEVEL` | `INFO` | Root log level; task traces are captured regardless |

### LangSmith tracing

Tracing is opt-in because traces contain legal prompts, uploaded document text
and model output. To enable it, set `LANGSMITH_TRACING=true` and
`LANGSMITH_API_KEY=<your-key>` in `.env`. Optionally set
`LANGSMITH_AGENT_ID` and `LANGSMITH_AGENT_ENVIRONMENT`; when using agent
addressing, do not also set `LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT` or
`LANGCHAIN_SESSION`. The workflow root is traced with `@traceable`, and direct
OpenAI SDK calls are wrapped with `wrap_openai`.

## Frontend

`frontend/` is a Next.js static export. Build it with:

```bash
cd agentx/frontend
npm ci
npm run build
```

FastAPI serves `frontend/out/` at `/` when it exists; otherwise `/` redirects to
the committed legacy demo at `/ui/`. The Docker image builds the frontend
automatically. See `frontend/README.md` for details.

## Tests

```bash
cd agentx
python -m pytest -q
```

On Windows with the local virtualenv:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

The suite is fully offline: `tests/conftest.py` clears API keys, disables
LangSmith and Postgres, and mocks the LLM. Live-service tests are opt-in with
`REDIS_INTEGRATION=1` and `POSTGRES_INTEGRATION=1`; the LLM remains mocked.

## Docker

Run from `agentx/`:

```bash
docker compose -f docker/docker-compose.yml up --build
```

This starts only the API by default, using in-memory memory. Postgres is
optional and will not block startup:

```bash
# In-memory memory + Postgres chat history
docker compose -f docker/docker-compose.yml --profile postgres up --build

# Redis-backed memory
MEMORY_BACKEND=redis docker compose -f docker/docker-compose.yml --profile redis up --build
```

On Windows PowerShell:

```powershell
$env:MEMORY_BACKEND = "redis"
docker compose -f docker/docker-compose.yml --profile redis up --build
```

Compose reads `agentx/.env` when present; without it the API runs in offline
fallback mode. The image installs the pinned root `requirements.txt` from PyPI
and serves the built Next.js export from the same container on port `8000`.
Redis data and Postgres data use named volumes.

## Demo scripts

```bash
cd agentx

# Requires a running API
python scripts/demo.py "Analyze contract X for risks"

# No server required
python scripts/demo.py --local "Analyze contract X for risks"

# Memory contract smoke test
python scripts/test_memory.py
```

Set `AGENTX_TOKEN` when auth is enabled. Set `AGENTX_URL` to point the demo at a
non-default server URL.

## Build stages

The eight-stage implementation notes are in `docs/`. They describe the
incremental path from the FastAPI skeleton through memory, agents, the registry,
orchestration, API integration, delegation, and logging/security/testing.

## Known limitations

- `PostgresMemoryStore` and `FaissMemoryStore` are structural stubs. Only the
  in-memory and Redis `MemoryStore` backends are functional. Postgres is used
  for optional chat history, not for agent memory.
- The LLM provider is **OpenRouter** through its OpenAI-compatible API, not the
  OpenAI API directly.
- Task state and task logs are held in process and are lost on restart. Chat
  history survives restarts when Postgres is enabled.
- Authentication is a single shared token, and rate limiting is per process.
- Scanned/image-only PDFs need OCR before upload; the service extracts embedded
  text only.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 tensormax.
