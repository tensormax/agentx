"""FastAPI entrypoint: startup wiring, routers and health check."""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# psycopg async does not support Windows' default Proactor event loop.
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

from fastapi import Depends, FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import agents, conversations, logs, tasks
from app.api.schemas import HealthResponse
from app.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger, get_task_log_store, log_event
from app.core.security import setup_security, verify_auth
from app.memory.store import create_memory_store
from app.orchestrator.graph import configure_orchestrator
from app.services.history_service import HistoryService
from app.services.task_runner import TaskRunner
from scripts.seed_agents import seed_agents

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    get_task_log_store().clear()

    memory_store = create_memory_store()
    agent_manager = seed_agents(memory_store)
    configure_orchestrator(agent_manager, memory_store)

    history_service = HistoryService(settings.DATABASE_URL)
    await history_service.initialize()

    app.state.memory_store = memory_store
    app.state.agent_manager = agent_manager
    app.state.history_service = history_service
    app.state.task_runner = TaskRunner(agent_manager, history_service=history_service)

    log_event(
        "app.startup",
        environment=settings.ENV,
        memory_backend=settings.MEMORY_BACKEND,
        history_status=history_service.status(),
        langsmith_tracing="enabled" if getattr(settings, "LANGSMITH_TRACING", False) else "disabled",
        agents=agent_manager.list_agents(),
    )
    try:
        yield
    finally:
        await history_service.close()
        log_event("app.shutdown")


app = FastAPI(
    title="AgentX — Multi-Agent Collaboration Framework",
    description="Specialised legal agents collaborating through context-aware workflows.",
    version="0.1.0",
    lifespan=lifespan,
)

setup_security(app)
register_exception_handlers(app)

app.include_router(tasks.router)
app.include_router(agents.router)
app.include_router(logs.router)
app.include_router(conversations.router)

# Legacy zero-build demo UI: plain HTML/CSS/JS served by the same API process.
WEB_DIR = Path(__file__).resolve().parents[1] / "web"
app.mount("/ui", StaticFiles(directory=WEB_DIR, html=True), name="ui")

@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    settings = get_settings()
    memory_status = "ok"
    if settings.MEMORY_BACKEND == "redis":
        store = getattr(app.state, "memory_store", None)
        if store is None:
            memory_status = "unavailable: store not initialized"
        else:
            try:
                memory_status = "ok" if store.ping() else "unavailable: ping returned false"
            except Exception as exc:
                memory_status = f"unavailable: {exc}"
    history_service = getattr(app.state, "history_service", None)
    history_status = history_service.status() if history_service else "disabled"
    return HealthResponse(
        status="ok",
        environment=settings.ENV,
        memory_backend=settings.MEMORY_BACKEND,
        memory_status=memory_status,
        history_status=history_status,
        tracing_status="enabled" if getattr(settings, "LANGSMITH_TRACING", False) else "disabled",
    )


# Optional Next.js frontend. Registered last so every API route above wins over
# this catch-all mount. `frontend/out` is produced by `npm run build` in
# `frontend/` (or by the multi-stage Docker build).
FRONTEND_OUT = Path(__file__).resolve().parents[1] / "frontend" / "out"
FRONTEND_READY = (FRONTEND_OUT / "index.html").is_file()
if FRONTEND_READY:
    app.mount("/", StaticFiles(directory=FRONTEND_OUT, html=True), name="frontend")
else:
    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/ui/")
