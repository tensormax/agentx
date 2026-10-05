"""Async task submission, status polling and log access for the API layer."""

from __future__ import annotations

import asyncio
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from app.agents.registry import AgentManager
from app.api.schemas import LogEntry, TaskRequest, TaskResponse, TaskStatus
from app.core.exceptions import TaskNotFoundError
from app.core.logging import get_logger, get_task_log_store, log_event
from app.orchestrator.graph import get_orchestrator, run_workflow
from app.services.history_service import HistoryService

logger = get_logger("services.task_runner")


class TaskRunner:
    """Keeps route handlers thin: submit, poll status, read structured logs."""

    def __init__(
        self,
        manager: AgentManager,
        workflow_fn: Callable[..., Any] | None = None,
        history_service: HistoryService | None = None,
    ) -> None:
        self.manager = manager
        self._workflow_fn = workflow_fn or run_workflow
        # Only the default workflow accepts an orchestrator override; injected
        # fakes in tests keep the original single-argument contract.
        self._uses_default_workflow = workflow_fn is None
        self.history_service = history_service
        self._tasks: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._background: set[asyncio.Task] = set()

    async def submit(self, task_request: TaskRequest) -> str:
        """Register a task and start the workflow in the background."""

        task_id = task_request.task_id or str(uuid.uuid4())
        with self._lock:
            self._tasks[task_id] = {
                "task_id": task_id,
                "status": TaskStatus.RECEIVED,
                "conversation_id": task_request.history_conversation_id,
                "output_data": None,
                "errors": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        log_event("task.submitted", task_id=task_id, query=task_request.query)
        await self._persist_prompt(task_id, task_request)

        # Bind the task to the graph that exists at submission time so a later
        # agent add/remove (graph rebuild) cannot swap it mid-flight.
        orchestrator = get_orchestrator() if self._uses_default_workflow else None
        background = asyncio.create_task(self._execute(task_id, task_request, orchestrator))
        self._background.add(background)
        background.add_done_callback(self._background.discard)
        return task_id

    async def _execute(
        self, task_id: str, task_request: TaskRequest, orchestrator: Any | None = None
    ) -> None:
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id]["status"] = TaskStatus.PROCESSING
        log_event("task.processing", task_id=task_id)
        try:
            # The LLM client and LangGraph graph are synchronous; offload them
            # so concurrent HTTP requests never block the event loop.
            bound_request = _with_task_id(task_request, task_id)
            if self._uses_default_workflow:
                response = await asyncio.to_thread(
                    self._workflow_fn,
                    bound_request,
                    orchestrator=orchestrator,
                )
            else:
                response = await asyncio.to_thread(self._workflow_fn, bound_request)
            try:
                response_status = TaskStatus(response.status)
            except ValueError:
                response_status = TaskStatus.COMPLETE
            with self._lock:
                self._tasks[task_id].update(
                    {
                        "status": response_status,
                        "output_data": response.output_data,
                        "errors": list(response.errors),
                    }
                )
            log_event("task.completed", task_id=task_id, status=response_status.value)
            await self._persist_response(task_id, task_request, response.output_data)
        except Exception as exc:  # noqa: BLE001 - background failure boundary
            detail = f"{type(exc).__name__}: {exc}"
            with self._lock:
                self._tasks[task_id].update(
                    {
                        "status": TaskStatus.FAILED,
                        "errors": [detail],
                        "output_data": {"error": detail, "fallback": True},
                    }
                )
            logger.exception("task failed: %s", task_id)
            log_event("task.failed", task_id=task_id, level="ERROR", detail=detail)

    async def _persist_prompt(self, task_id: str, task_request: TaskRequest) -> None:
        """Store the user turn when the client supplied an explicit conversation."""

        conversation_id = task_request.history_conversation_id
        if not conversation_id or not self.history_service or not self.history_service.enabled:
            return
        attachments = dict(task_request.document_info)
        if task_request.document_text:
            attachments["document_text"] = task_request.document_text
        if task_request.metadata.get("source_type"):
            attachments["source_type"] = task_request.metadata["source_type"]
        try:
            await self.history_service.record_prompt(
                conversation_id, task_request.query, attachments
            )
        except Exception as exc:  # noqa: BLE001 - history must never break tasks
            logger.warning("could not persist prompt for task %s: %s", task_id, exc)

    async def _persist_response(
        self, task_id: str, task_request: TaskRequest, output_data: dict[str, Any]
    ) -> None:
        """Store the consolidated agent response and its trace."""

        conversation_id = task_request.history_conversation_id
        if not conversation_id or not self.history_service or not self.history_service.enabled:
            return
        final_answer = output_data.get("final_answer")
        if not isinstance(final_answer, str) or not final_answer:
            final_answer = "The workflow completed without a synthesised answer."
        trace = {
            "task_id": task_id,
            "output_data": output_data,
            "errors": list(self.get_status(task_id).errors),
            "logs": [entry.model_dump(mode="json") for entry in self.get_logs(task_id)],
        }
        try:
            await self.history_service.record_response(conversation_id, final_answer, trace)
        except Exception as exc:  # noqa: BLE001 - history must never break tasks
            logger.warning("could not persist response for task %s: %s", task_id, exc)

    def get_status(self, task_id: str) -> TaskResponse:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise TaskNotFoundError(f"Unknown task_id {task_id!r}")
            return TaskResponse(
                task_id=task_id,
                status=task["status"],
                conversation_id=task.get("conversation_id"),
                output_data=task["output_data"],
                errors=list(task["errors"]),
            )

    def get_logs(self, task_id: str) -> list[LogEntry]:
        # Unknown ids simply have no logs yet (polling may start immediately).
        return get_task_log_store().list(task_id)

    async def wait_for(self, task_id: str, timeout: float = 30.0) -> TaskResponse:
        """Convenience helper for scripts/tests that need the final result."""

        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            status = self.get_status(task_id)
            if status.status in (TaskStatus.COMPLETE, TaskStatus.FAILED):
                return status
            await asyncio.sleep(0.01)
        raise TimeoutError(f"Task {task_id!r} did not finish within {timeout}s")


def _with_task_id(request: TaskRequest, task_id: str) -> TaskRequest:
    """Ensure the workflow sees the same id assigned at submission time."""

    if request.task_id == task_id:
        return request
    return TaskRequest(
        task_id=task_id,
        conversation_id=request.conversation_id,
        input_data=dict(request.input_data),
        metadata=dict(request.metadata),
    )
