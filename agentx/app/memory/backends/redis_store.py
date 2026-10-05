"""Redis-backed implementation of the MemoryStore contract.

Records are stored as JSON in a Redis list per ``(agent_id, conversation_id)``.
The client is created lazily, so changing ``MEMORY_BACKEND=redis`` never breaks
imports and failing servers surface as ``MemoryStoreUnavailable`` rather than
an opaque connection traceback.
"""

from __future__ import annotations

import json
from typing import Any

import redis

from app.api.schemas import MemoryRecord
from app.config import get_settings
from app.core.exceptions import MemoryStoreUnavailable
from app.core.logging import get_logger
from app.memory.store import MemoryStore

logger = get_logger("memory.redis")

KEY_PREFIX = "agentx:memory"


def _key(agent_id: str, conversation_id: str) -> str:
    return f"{KEY_PREFIX}:{agent_id}:{conversation_id}"


class RedisMemoryStore(MemoryStore):
    """Persistent memory using Redis lists of serialised ``MemoryRecord`` objects."""

    def __init__(
        self,
        url: str | None = None,
        *,
        ttl_seconds: int | None = None,
        client: Any | None = None,
    ) -> None:
        settings = get_settings()
        self.url = url or settings.REDIS_URL
        self.ttl_seconds = (
            settings.MEMORY_TTL_SECONDS if ttl_seconds is None else ttl_seconds
        )
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = redis.Redis.from_url(
                self.url, decode_responses=True, socket_connect_timeout=2
            )
        return self._client

    def ping(self) -> bool:
        """Health check used by the optional integration test / startup probes."""

        try:
            return bool(self.client.ping())
        except redis.RedisError as exc:
            raise MemoryStoreUnavailable(f"Redis ping failed: {exc}") from exc

    def save_context(self, agent_id: str, conversation_id: str, data: dict) -> None:
        key = _key(agent_id, conversation_id)
        record = MemoryRecord(
            agent_id=agent_id,
            conversation_id=conversation_id,
            data=dict(data),
        )
        payload = record.model_dump_json()
        try:
            self.client.rpush(key, payload)
            if self.ttl_seconds > 0:
                self.client.expire(key, self.ttl_seconds)
        except redis.RedisError as exc:
            raise MemoryStoreUnavailable(
                f"Could not save memory to Redis ({key}): {exc}"
            ) from exc

    def load_context(self, agent_id: str, conversation_id: str) -> list[MemoryRecord]:
        key = _key(agent_id, conversation_id)
        try:
            raw_records = self.client.lrange(key, 0, -1)
        except redis.RedisError as exc:
            raise MemoryStoreUnavailable(
                f"Could not load memory from Redis ({key}): {exc}"
            ) from exc

        records: list[MemoryRecord] = []
        for raw in raw_records:
            try:
                records.append(MemoryRecord.model_validate(json.loads(raw)))
            except (ValueError, TypeError) as exc:
                logger.warning("Skipping corrupt Redis memory record: %s", exc)
        return records
