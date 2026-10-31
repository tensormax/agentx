# Stage 2 — Memory Store

## Goal
Build the memory interface before any agent needs it. Agents will depend on this abstraction, not on a specific backend — so get the contract right now.

## Files to create
```
app/memory/store.py
app/memory/backends/in_memory.py
app/memory/backends/redis_store.py      (stub only — implement later)
app/memory/backends/postgres_store.py   (stub only — implement later)
app/memory/backends/faiss_store.py      (optional stub — vector/semantic memory)
```

## What to build
- `store.py`: abstract `MemoryStore` base class (or `Protocol`) with two methods, matching the LLD:
  - `save_context(agent_id, conversation_id, data)`
  - `load_context(agent_id, conversation_id)`
- `in_memory.py`: dict-based implementation — `{agent_id: {conversation_id: [MemoryRecord, ...]}}`. This is what you'll actually use through dev and demo.
- `redis_store.py` / `postgres_store.py`: same interface, `NotImplementedError` methods for now — just prove the swap is structurally possible.
- `faiss_store.py` (optional): same interface, backed by a FAISS index for semantic recall of past context. Leave as a stub unless you need similarity search over memory.
- `MemoryRecord` model (agent_id, conversation_id, data, timestamp) in `api/schemas.py` or a new `memory/models.py`.

## Agent behavior at this stage
Still none — but write a throwaway script (`scripts/test_memory.py`) that saves and loads a fake context for a fake agent_id, to prove the interface works before any real agent touches it.

## Definition of done
- `save_context` → `load_context` round-trips correctly for the in-memory backend.
- Setting `MEMORY_BACKEND` to `redis`, `postgres`, or `faiss` in config doesn't break imports (even if those backends aren't functional yet).
- No agent code depends on `in_memory.py` directly — only on the `MemoryStore` interface.
