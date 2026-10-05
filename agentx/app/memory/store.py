"""Backend-agnostic memory interface used by every agent and the orchestrator."""

from __future__ import annotations

import importlib
from abc import ABC, abstractmethod

from app.api.schemas import MemoryRecord
from app.config import get_settings

_BACKEND_PATHS = {
    "in_memory": "app.memory.backends.in_memory.InMemoryStore",
    "redis": "app.memory.backends.redis_store.RedisMemoryStore",
    "postgres": "app.memory.backends.postgres_store.PostgresMemoryStore",
    "faiss": "app.memory.backends.faiss_store.FaissMemoryStore",
}


class MemoryStore(ABC):
    """Two-method contract: save and load context per agent/conversation."""

    @abstractmethod
    def save_context(
        self, agent_id: str, conversation_id: str, data: dict
    ) -> None:
        """Append a context record for ``(agent_id, conversation_id)``."""

    @abstractmethod
    def load_context(self, agent_id: str, conversation_id: str) -> list[MemoryRecord]:
        """Return all records for ``(agent_id, conversation_id)`` (oldest first)."""


def create_memory_store(backend: str | None = None) -> MemoryStore:
    """Instantiate the configured backend without importing unused ones."""

    name = (backend or get_settings().MEMORY_BACKEND).strip().lower()
    if name not in _BACKEND_PATHS:
        raise ValueError(
            f"Unsupported memory backend {name!r}; expected {sorted(_BACKEND_PATHS)}"
        )
    module_path, class_name = _BACKEND_PATHS[name].rsplit(".", 1)
    module = importlib.import_module(module_path)
    return getattr(module, class_name)()
