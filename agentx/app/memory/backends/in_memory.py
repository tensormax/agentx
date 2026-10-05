"""Process-local memory backend used for development and demos."""

from __future__ import annotations

import threading
from collections import defaultdict

from app.api.schemas import MemoryRecord
from app.memory.store import MemoryStore


class InMemoryStore(MemoryStore):
    """Dict-based store: ``{agent_id: {conversation_id: [MemoryRecord, ...]}}``."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, list[MemoryRecord]]] = defaultdict(
            lambda: defaultdict(list)
        )
        self._lock = threading.RLock()

    def save_context(self, agent_id: str, conversation_id: str, data: dict) -> None:
        record = MemoryRecord(
            agent_id=agent_id,
            conversation_id=conversation_id,
            data=dict(data),
        )
        with self._lock:
            self._store[agent_id][conversation_id].append(record)

    def load_context(self, agent_id: str, conversation_id: str) -> list[MemoryRecord]:
        with self._lock:
            return list(self._store.get(agent_id, {}).get(conversation_id, []))

    def clear(self, agent_id: str | None = None, conversation_id: str | None = None) -> None:
        """Test/demo helper: drop some or all stored records."""

        with self._lock:
            if agent_id is None:
                self._store.clear()
            elif conversation_id is None:
                self._store.pop(agent_id, None)
            else:
                self._store.get(agent_id, {}).pop(conversation_id, None)
