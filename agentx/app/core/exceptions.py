"""Domain exceptions and their HTTP mappings."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AgentXError(Exception):
    """Base class for all framework errors."""


class AgentProcessingError(AgentXError):
    """An agent failed to produce a usable result."""


class AgentNotFoundError(AgentXError):
    """The requested agent_id is not registered."""


class MemoryStoreUnavailable(AgentXError):
    """The configured memory backend could not be reached."""


class LLMTimeoutError(AgentXError):
    """The LLM call exceeded its deadline (surfaces as a fallback)."""


class InvalidTaskError(AgentXError):
    """The submitted task is malformed."""


class PDFIngestError(AgentXError):
    """An uploaded PDF could not be read or contained no usable text."""


class TaskNotFoundError(AgentXError):
    """No task exists for the given id."""


class ConversationNotFoundError(AgentXError):
    """No conversation exists for the given id."""


class HistoryUnavailable(AgentXError):
    """Postgres chat history is not configured or could not be reached."""


def register_exception_handlers(app: FastAPI) -> None:
    """Attach handlers mapping domain errors to the documented HTTP codes."""

    @app.exception_handler(AgentNotFoundError)
    @app.exception_handler(TaskNotFoundError)
    @app.exception_handler(InvalidTaskError)
    @app.exception_handler(PDFIngestError)
    async def _client_error(request: Request, exc: AgentXError) -> JSONResponse:
        return JSONResponse(
            status_code=404 if isinstance(exc, (AgentNotFoundError, TaskNotFoundError)) else 400,
            content={"error": type(exc).__name__, "detail": str(exc)},
        )

    @app.exception_handler(ConversationNotFoundError)
    async def _not_found_error(request: Request, exc: AgentXError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"error": type(exc).__name__, "detail": str(exc)},
        )

    @app.exception_handler(HistoryUnavailable)
    async def _history_unavailable(request: Request, exc: AgentXError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"error": type(exc).__name__, "detail": str(exc)},
        )

    @app.exception_handler(MemoryStoreUnavailable)
    @app.exception_handler(LLMTimeoutError)
    @app.exception_handler(AgentProcessingError)
    async def _degraded_error(request: Request, exc: AgentXError) -> JSONResponse:
        # LLM/agent failures degrade to a fallback response rather than a 500.
        return JSONResponse(
            status_code=200,
            content={
                "error": type(exc).__name__,
                "detail": str(exc),
                "fallback": True,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": "ValidationError", "detail": exc.errors()},
        )
