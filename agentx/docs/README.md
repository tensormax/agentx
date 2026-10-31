# AgentX — Multi-Agent Collaboration Framework

Specialized legal AI agents collaborating through dynamic, context-aware workflows.
**Stack:** Python, FastAPI, LangGraph, Langchain, OpenRouter (OpenAI-compatible API).

## Directory structure

```
agentx/
├── app/
│   ├── main.py                     # FastAPI entrypoint
│   ├── config.py                   # Settings from .env
│   ├── api/
│   │   ├── routes/
│   │   │   ├── tasks.py            # POST /tasks, POST /tasks/upload, GET /tasks/{id}
│   │   │   ├── agents.py           # GET/POST/DELETE /agents
│   │   │   ├── logs.py             # GET /logs/{task_id}
│   │   │   └── conversations.py    # Postgres-backed /conversations routes
│   │   └── schemas.py              # Pydantic models
│   ├── orchestrator/
│   │   ├── graph.py                # LangGraph StateGraph / run_workflow
│   │   ├── state.py                # AgentState
│   │   ├── router.py               # select_next_agent
│   │   └── synthesis.py            # final-answer synthesis + fallback
│   ├── agents/
│   │   ├── base.py                 # LegalAgent base class
│   │   ├── contract_review.py
│   │   ├── case_analysis.py
│   │   ├── risk_analysis.py
│   │   └── registry.py             # AgentManager
│   ├── memory/
│   │   ├── store.py                # MemoryStore interface
│   │   └── backends/
│   │       ├── in_memory.py
│   │       ├── redis_store.py
│   │       ├── postgres_store.py
│   │       └── faiss_store.py      # optional vector memory
│   ├── llm/
│   │   └── client.py               # OpenRouter client + retry/backoff
│   ├── ingestion/
│   │   └── pdf.py                  # in-memory PDF text extraction
│   ├── services/
│   │   ├── task_runner.py          # async task execution & log querying
│   │   └── history_service.py      # optional Postgres chat history
│   ├── db/
│   │   └── models.py               # conversation/message tables
│   ├── core/
│   │   ├── logging.py
│   │   ├── exceptions.py
│   │   └── security.py
│   └── models/
│       └── db_models.py            # optional future task/log persistence
├── tests/
│   ├── test_api/
│   ├── test_agents/
│   ├── test_ingestion/
│   ├── test_memory/
│   ├── test_orchestrator/
│   └── conftest.py
├── scripts/
│   ├── seed_agents.py
│   ├── demo.py
│   └── test_memory.py
├── web/                            # legacy zero-build UI
├── frontend/                       # Next.js static export
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
├── docs/
├── .env.example
├── requirements.txt
├── pyproject.toml
└── README.md
```

## Build stages

| # | Stage | Result |
|---|-------|--------|
| 1 | [Core skeleton & config](01-core-skeleton.md) | Running FastAPI app with stub `/tasks` |
| 2 | [Memory store](02-memory-store.md) | `MemoryStore` interface + in-memory backend |
| 3 | [Base agent](03-base-agent.md) | `LegalAgent` + `ContractReviewAgent` via OpenRouter |
| 4 | [Agent registry](04-agent-registry.md) | `AgentManager` with 3 agents registered |
| 5 | [Orchestrator](05-orchestrator.md) | LangGraph workflow routing one agent |
| 6 | [API integration](06-api-integration.md) | End-to-end via `TaskRunner` |
| 7 | [Multi-agent delegation](07-multi-agent-delegation.md) | Conditional agent hand-offs |
| 8 | [Logging, security & testing](08-logging-security-testing.md) | Hardened, tested, containerized |

## Quick start (after Stage 1)

```bash
cp .env.example .env     # add OPENROUTER_API_KEY
uvicorn app.main:app --reload
```
