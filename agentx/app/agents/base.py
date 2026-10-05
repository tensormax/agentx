"""Abstract base class shared by all legal agents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from langchain_core.prompts import ChatPromptTemplate

from app.api.schemas import AgentResponse, MemoryRecord
from app.core.logging import log_event
from app.memory.store import MemoryStore

# All agents also write their output under this pseudo-agent so later agents in
# a workflow can read earlier findings without extending the two-method
# MemoryStore interface.
SHARED_CONTEXT_AGENT = "workflow"

# LangChain owns prompt assembly; the rendered messages still go through the
# existing call_llm wrapper so retry, key fallback and tracing are unchanged.
_AGENT_PROMPT_TEMPLATE = ChatPromptTemplate.from_messages(
    [
        ("system", "{system_prompt}"),
        (
            "human",
            "{task}\n"
            "PRIOR FINDINGS:\n{prior}\n\n"
            "{document_section}"
            "{request_label}\n{query}\n\n"
            "{instructions}",
        ),
    ]
)


class LegalAgent(ABC):
    """A single-responsibility agent with its own memory view."""

    description: str = ""

    def __init__(
        self,
        agent_id: str,
        memory_store: MemoryStore,
        *,
        description: str = "",
    ) -> None:
        self.agent_id = agent_id
        self.memory_store = memory_store
        if description:
            self.description = description

    @abstractmethod
    def process_input(self, context: dict[str, Any]) -> AgentResponse:
        """Process a task context and return a normalised response."""

    # --- context helpers --------------------------------------------------
    @staticmethod
    def _get(context: dict[str, Any], key: str, default: Any = None) -> Any:
        return context.get(key, default)

    @classmethod
    def task_id(cls, context: dict[str, Any]) -> str:
        return str(cls._get(context, "task_id", "unknown-task"))

    @classmethod
    def conversation_id(cls, context: dict[str, Any]) -> str:
        return str(
            cls._get(context, "conversation_id")
            or cls._get(context, "task_id")
            or "default"
        )

    @classmethod
    def query(cls, context: dict[str, Any]) -> str:
        value = cls._get(context, "query", "")
        return value if isinstance(value, str) else str(value)

    @classmethod
    def document_text(cls, context: dict[str, Any]) -> str:
        """Text extracted from an uploaded PDF, or an empty string."""

        value = cls._get(context, "document_text", "")
        return value if isinstance(value, str) else ""

    @classmethod
    def document_section(cls, context: dict[str, Any], limit: int = 16000) -> str:
        """Prompt section for an attached document, bounded to keep costs sane."""

        text = cls.document_text(context).strip()
        if not text:
            return ""
        if len(text) > limit:
            text = text[:limit] + "\n[...attached document truncated for this prompt...]"
        return f"ATTACHED DOCUMENT TEXT:\n{text}\n"

    @classmethod
    def build_prompt(
        cls,
        *,
        system_prompt: str,
        task: str,
        prior: str,
        query: str,
        instructions: str,
        context: dict[str, Any],
        request_label: str = "REQUEST:",
    ) -> tuple[str, str]:
        """Render the shared agent prompt through LangChain.

        Returns ``(system, prompt)`` so callers keep passing the same two
        values to ``call_llm``; only the assembly is delegated to LangChain.
        """

        messages = _AGENT_PROMPT_TEMPLATE.format_messages(
            system_prompt=system_prompt,
            task=task,
            prior=prior,
            document_section=cls.document_section(context),
            request_label=request_label,
            query=query,
            instructions=instructions,
        )
        return str(messages[0].content), str(messages[1].content)

    # --- memory helpers ---------------------------------------------------
    def _load_memory(self, conversation_id: str) -> list[MemoryRecord]:
        """Recall this agent's prior records for the conversation."""

        return self.memory_store.load_context(self.agent_id, conversation_id)

    def _save_memory(self, conversation_id: str, data: dict[str, Any]) -> None:
        """Persist this agent's output for the conversation."""

        self.memory_store.save_context(self.agent_id, conversation_id, data)
        log_event(
            "agent.memory_saved",
            task_id=str(data.get("task_id", "unknown-task")),
            agent_id=self.agent_id,
            conversation_id=conversation_id,
        )

    def _shared_context(self, conversation_id: str) -> list[MemoryRecord]:
        """Findings produced by earlier agents in the same workflow."""

        return self.memory_store.load_context(SHARED_CONTEXT_AGENT, conversation_id)

    @staticmethod
    def format_prior_context(records: list[MemoryRecord], limit: int = 6) -> str:
        """Render prior records as a compact prompt section."""

        if not records:
            return "None."
        lines: list[str] = []
        for record in records[-limit:]:
            agent = record.data.get("agent_id", record.agent_id)
            output = record.data.get("output_data", record.data)
            analysis = output.get("analysis", output) if isinstance(output, dict) else output
            lines.append(f"- [{agent}] {str(analysis)[:600]}")
        return "\n".join(lines)

    @classmethod
    def response(
        cls,
        context: dict[str, Any],
        output_data: dict[str, Any],
        *,
        errors: list[str] | None = None,
        status: str = "complete",
    ) -> AgentResponse:
        return AgentResponse(
            task_id=cls.task_id(context),
            output_data=output_data,
            status=status,
            errors=errors or [],
        )
