"""Stage 2 smoke test: prove the memory contract round-trips without agents."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.memory.backends.in_memory import InMemoryStore


def main() -> None:
    store = InMemoryStore()
    store.save_context("fake_agent", "fake_conversation", {"query": "Analyse clause 7"})
    records = store.load_context("fake_agent", "fake_conversation")

    assert len(records) == 1, records
    assert records[0].data["query"] == "Analyse clause 7"
    assert records[0].agent_id == "fake_agent"
    assert store.load_context("fake_agent", "other_conversation") == []
    print("Memory round-trip OK:", records[0].model_dump())


if __name__ == "__main__":
    main()
