"""Redis memory backend tests using a fake client (no Redis server required)."""

from __future__ import annotations

import json
import os

import pytest
import redis

from app.core.exceptions import MemoryStoreUnavailable
from app.memory.backends.redis_store import KEY_PREFIX, RedisMemoryStore, _key
from app.memory.store import create_memory_store


class FakeRedis:
    """Minimal subset of redis-py used by RedisMemoryStore."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}
        self.expirations: dict[str, int] = {}
        self.fail = False

    def _check(self) -> None:
        if self.fail:
            raise redis.RedisError("connection lost")

    def rpush(self, key: str, value: str) -> int:
        self._check()
        self.lists.setdefault(key, []).append(value)
        return len(self.lists[key])

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        self._check()
        values = self.lists.get(key, [])
        return values[start : None if end == -1 else end + 1]

    def expire(self, key: str, ttl: int) -> bool:
        self._check()
        self.expirations[key] = ttl
        return True

    def ping(self) -> bool:
        self._check()
        return True


def test_redis_roundtrip_preserves_order_and_isolation():
    client = FakeRedis()
    store = RedisMemoryStore(url="redis://fake", client=client)

    store.save_context("contract_review", "c-1", {"analysis": "first"})
    store.save_context("contract_review", "c-1", {"analysis": "second"})
    store.save_context("contract_review", "c-2", {"analysis": "other conversation"})
    store.save_context("risk_analysis", "c-1", {"analysis": "other agent"})

    records = store.load_context("contract_review", "c-1")
    assert [record.data["analysis"] for record in records] == ["first", "second"]
    assert all(record.agent_id == "contract_review" for record in records)
    assert all(record.conversation_id == "c-1" for record in records)
    assert len(store.load_context("contract_review", "c-2")) == 1
    assert len(store.load_context("risk_analysis", "c-1")) == 1
    assert set(client.lists) == {
        _key("contract_review", "c-1"),
        _key("contract_review", "c-2"),
        _key("risk_analysis", "c-1"),
    }
    assert all(key.startswith(KEY_PREFIX) for key in client.lists)


def test_ttl_is_applied_when_configured():
    client = FakeRedis()
    store = RedisMemoryStore(url="redis://fake", client=client, ttl_seconds=60)
    store.save_context("agent", "conv", {"analysis": "expires"})
    assert client.expirations[_key("agent", "conv")] == 60


def test_no_expire_when_ttl_disabled():
    client = FakeRedis()
    store = RedisMemoryStore(url="redis://fake", client=client, ttl_seconds=0)
    store.save_context("agent", "conv", {"analysis": "forever"})
    assert client.expirations == {}


def test_connection_errors_become_domain_exception():
    client = FakeRedis()
    store = RedisMemoryStore(url="redis://fake", client=client)
    client.fail = True

    with pytest.raises(MemoryStoreUnavailable):
        store.save_context("agent", "conv", {"analysis": "x"})
    with pytest.raises(MemoryStoreUnavailable):
        store.load_context("agent", "conv")
    with pytest.raises(MemoryStoreUnavailable):
        store.ping()


def test_corrupt_record_is_skipped():
    client = FakeRedis()
    client.lists[_key("agent", "conv")] = ["{not json}", json.dumps({"bad": "record"})]
    store = RedisMemoryStore(url="redis://fake", client=client)
    assert store.load_context("agent", "conv") == []


def test_factory_builds_redis_store_without_connecting():
    store = create_memory_store("redis")
    assert isinstance(store, RedisMemoryStore)


@pytest.mark.skipif(
    os.getenv("REDIS_INTEGRATION") != "1",
    reason="Set REDIS_INTEGRATION=1 with a Redis server to run this test",
)
def test_real_redis_integration():
    store = RedisMemoryStore()
    store.ping()
    store.save_context("integration", "c-1", {"analysis": "live"})
    records = store.load_context("integration", "c-1")
    assert records[-1].data["analysis"] == "live"
