"""LangGraph StateGraph that drives agents through the registry.

``run_workflow`` is the single entry point used by the API layer and by direct
scripts/tests. State is persisted to the shared memory after every node so a
crash mid-workflow does not lose earlier agent output.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

# Import config first so .env values are in os.environ before LangSmith initialises.
from app.config import get_settings, settings as _settings
from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from app.agents.base import SHARED_CONTEXT_AGENT
from app.agents.registry import AgentManager
from app.api.schemas import AgentResponse, TaskRequest
from app.core.logging import get_logger, log_event
from app.memory.store import MemoryStore, create_memory_store
from app.orchestrator.router import select_next_agent
from app.orchestrator.state import AgentState
from app.orchestrator.synthesis import synthesize_outputs

logger = get_logger("orchestrator")


def _as_request(task_request: TaskRequest | dict[str, Any]) -> TaskRequest:
    if isinstance(task_request, TaskRequest):
        return task_request
    if isinstance(task_request, dict):
        input_data = dict(task_request.get("input_data") or {})
        # Allow the shorthand run_workflow({"query": "..."}).
        for key in ("query", "conversation_id"):
            if key in task_request and key not in input_data:
                input_data[key] = task_request[key]
        metadata = dict(task_request.get("metadata") or {})
        if task_request.get("conversation_id") and "conversation_id" not in metadata:
            metadata["conversation_id"] = task_request["conversation_id"]
        return TaskRequest(
            task_id=task_request.get("task_id"),
            conversation_id=task_request.get("conversation_id"),
            input_data=input_data,
            metadata=metadata,
        )
    raise TypeError("task_request must be a TaskRequest or dict")


def _trace_workflow_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    """Log the task payload only, excluding the orchestrator instance itself."""

    request = inputs.get("task_request")
    if isinstance(request, TaskRequest):
        return {"task_request": request.model_dump(mode="json")}
    if isinstance(request, dict):
        return {"task_request": request}
    return {"task_request": str(request)}


class Orchestrator:
    """Owns one compiled graph bound to a manager and memory store."""

    def __init__(self, manager: AgentManager, memory_store: MemoryStore) -> None:
        self.manager = manager
        self.memory_store = memory_store
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(AgentState)
        builder.add_node("start", self._start_node)
        agent_ids = self.manager.list_agents()
        for agent_id in agent_ids:
            builder.add_node(agent_id, self._make_agent_node(agent_id))

        routes: dict[str, str] = {agent_id: agent_id for agent_id in agent_ids}
        routes[END] = END

        builder.add_edge(START, "start")
        builder.add_conditional_edges("start", select_next_agent, routes)
        for agent_id in agent_ids:
            builder.add_conditional_edges(agent_id, select_next_agent, routes)
        return builder.compile()

    @staticmethod
    def _start_node(state: AgentState) -> dict[str, Any]:
        task_id = state["task_id"]
        log_event("orchestrator.start", task_id=task_id, status="processing")
        return {
            "status": "processing",
            "history": list(state.get("history") or [])
            + [{"event": "start", "timestamp": datetime.now(timezone.utc).isoformat()}],
        }

    def _make_agent_node(self, agent_id: str) -> Callable[[AgentState], dict[str, Any]]:
        def agent_node(state: AgentState) -> dict[str, Any]:
            task_id = state["task_id"]
            conversation_id = state["conversation_id"]
            context = dict(state.get("context") or {})
            context.update(
                {
                    "task_id": task_id,
                    "conversation_id": conversation_id,
                    "prior_outputs": dict(state.get("output_data") or {}),
                    "document_text": str(state.get("document_text") or ""),
                    "document": dict(state.get("document") or {}),
                }
            )

            log_event(
                "orchestrator.node_enter",
                task_id=task_id,
                agent_id=agent_id,
                node=agent_id,
            )
            response = self.manager.get_agent(agent_id).process_input(context)

            output_data = {**(state.get("output_data") or {}), agent_id: response.output_data}
            history = list(state.get("history") or []) + [
                {
                    "agent_id": agent_id,
                    "event": "agent.completed",
                    "output": response.output_data,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ]
            visited = list(state.get("visited") or []) + [agent_id]
            updated_context = dict(context)
            if response.output_data.get("needs_risk_analysis"):
                updated_context["needs_risk_analysis"] = True

            # Persist after every node: crash-safe, and later agents can recall
            # earlier findings via MemoryStore under the shared conversation.
            self.memory_store.save_context(
                SHARED_CONTEXT_AGENT,
                conversation_id,
                {
                    "task_id": task_id,
                    "agent_id": agent_id,
                    "output_data": response.output_data,
                },
            )
            log_event(
                "orchestrator.node_exit",
                task_id=task_id,
                agent_id=agent_id,
                node=agent_id,
                status=response.status,
                delegation=bool(response.output_data.get("needs_risk_analysis")),
            )

            return {
                "context": updated_context,
                "history": history,
                "visited": visited,
                "current_agent": agent_id,
                "next_agent": None,
                "status": "complete",
                "output_data": output_data,
                "final_output": output_data,
                "errors": list(state.get("errors") or []) + list(response.errors),
            }

        return agent_node

    @traceable(
        run_type="chain",
        name="AgentX workflow",
        tags=["agentx", "langgraph"],
        metadata={"service": "agentx", "environment": _settings.ENV},
        process_inputs=_trace_workflow_inputs,
    )
    def run(self, task_request: TaskRequest | dict[str, Any]) -> AgentResponse:
        """Execute the graph as one LangSmith trace with nested LLM spans."""

        request = _as_request(task_request)
        available_agents = self.manager.list_agents()
        requested = request.metadata.get("agent_id") or request.input_data.get("agent_id")
        target_agent = requested.strip() if isinstance(requested, str) else ""
        if target_agent not in available_agents:
            target_agent = ""

        initial: AgentState = {
            "task_id": request.task_id or "unknown-task",
            "conversation_id": request.resolved_conversation_id,
            "context": {
                **request.input_data,
                "query": request.query,
                "document_text": request.document_text,
                "document": request.document_info,
                "task_id": request.task_id or "unknown-task",
                "conversation_id": request.resolved_conversation_id,
                "target_agent": target_agent,
            },
            "document_text": request.document_text,
            "document": request.document_info,
            "available_agents": available_agents,
            "history": [],
            "visited": [],
            "current_agent": None,
            "next_agent": None,
            "status": "received",
            "output_data": {},
            "final_output": {},
            "errors": [],
        }

        timeout = float(get_settings().WORKFLOW_TIMEOUT_SECONDS)
        deadline = time.monotonic() + timeout
        result: AgentState = initial
        timed_out = False
        # `values` emits the full state after each node; checking between
        # emissions lets us stop before the next node and keep partial output.
        for state in self.graph.stream(initial, stream_mode="values"):
            if time.monotonic() >= deadline:
                timed_out = True
                break
            result = state

        output = dict(result.get("final_output") or {})
        output["final_answer"] = synthesize_outputs(
            request.query, output, document_text=request.document_text
        )
        errors = list(result.get("errors") or [])
        if timed_out:
            result["status"] = "timeout"
            errors.append(
                f"Workflow timed out after {timeout:g}s; returning partial results"
            )
            log_event(
                "orchestrator.timeout",
                task_id=initial["task_id"],
                agents=result.get("visited", []),
                timeout_seconds=timeout,
            )
        else:
            log_event(
                "orchestrator.complete",
                task_id=initial["task_id"],
                agents=result.get("visited", []),
                synthesized=bool(output["final_answer"]),
            )
        return AgentResponse(
            task_id=initial["task_id"],
            output_data=output,
            status=str(result.get("status", "complete")),
            errors=errors,
        )


_orchestrator: Orchestrator | None = None
_orchestrator_lock = threading.Lock()


def configure_orchestrator(manager: AgentManager, memory_store: MemoryStore) -> Orchestrator:
    """Atomically bind a freshly compiled orchestrator (also used on agent changes)."""

    global _orchestrator
    fresh = Orchestrator(manager, memory_store)
    with _orchestrator_lock:
        _orchestrator = fresh
    return fresh


def get_orchestrator() -> Orchestrator:
    """Return the app-wide instance, lazily building a dev default if needed."""

    global _orchestrator
    with _orchestrator_lock:
        if _orchestrator is None:
            from scripts.seed_agents import seed_agents

            store = create_memory_store()
            _orchestrator = Orchestrator(seed_agents(store), store)
        return _orchestrator


def run_workflow(
    task_request: TaskRequest | dict[str, Any],
    *,
    orchestrator: Orchestrator | None = None,
) -> AgentResponse:
    """Run a task through the graph and return the final agent response."""

    return (orchestrator or get_orchestrator()).run(task_request)
