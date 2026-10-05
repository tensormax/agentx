"""Optional FAISS vector memory backend (stub).

Same two-method interface as every other backend. A future implementation can
embed ``data`` with an embedding model and keep a FAISS index per conversation
for semantic recall. Until then, calls fail explicitly instead of silently
pretending to persist context.
"""

from app.api.schemas import MemoryRecord
from app.memory.store import MemoryStore


class FaissMemoryStore(MemoryStore):
    def __init__(self, dimension: int = 384, index_path: str | None = None) -> None:
        self.dimension = dimension
        self.index_path = index_path

    def save_context(self, agent_id: str, conversation_id: str, data: dict) -> None:
        raise NotImplementedError(
            "FaissMemoryStore.save_context is not implemented yet; use in_memory"
        )

    def load_context(self, agent_id: str, conversation_id: str) -> list[MemoryRecord]:
        raise NotImplementedError(
            "FaissMemoryStore.load_context is not implemented yet; use in_memory"
        )
