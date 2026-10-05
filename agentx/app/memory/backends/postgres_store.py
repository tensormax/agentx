"""Postgres memory backend (structural stub — deliberately not functional yet).

Implements the ``MemoryStore`` contract so ``MEMORY_BACKEND=postgres`` is a
safe config change. A future implementation will persist ``MemoryRecord`` rows
via SQLAlchemy using ``Settings.DATABASE_URL``.
"""

from app.api.schemas import MemoryRecord
from app.memory.store import MemoryStore


class PostgresMemoryStore(MemoryStore):
    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn

    def save_context(self, agent_id: str, conversation_id: str, data: dict) -> None:
        raise NotImplementedError(
            "PostgresMemoryStore.save_context is not implemented yet; use in_memory"
        )

    def load_context(self, agent_id: str, conversation_id: str) -> list[MemoryRecord]:
        raise NotImplementedError(
            "PostgresMemoryStore.load_context is not implemented yet; use in_memory"
        )
