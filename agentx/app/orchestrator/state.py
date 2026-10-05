"""LangGraph state shape (TypedDict, as recommended by LangGraph)."""

from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    task_id: str
    conversation_id: str
    context: dict[str, Any]
    document_text: str
    document: dict[str, Any]
    available_agents: list[str]
    history: list[dict[str, Any]]
    visited: list[str]
    current_agent: str | None
    next_agent: str | None
    status: str
    output_data: dict[str, Any]
    final_output: dict[str, Any]
    errors: list[str]
