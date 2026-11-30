"""Demo AgentX: submit a task and print the synthesised answer + agent trace.

Usage (needs a running server):
    uvicorn app.main:app --reload
    python scripts/demo.py "Analyze contract X for risks"

Usage (no server required):
    python scripts/demo.py --local "Analyze contract X for risks"
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BASE_URL = os.getenv("AGENTX_URL", "http://localhost:8000")
TIMEOUT_SECONDS = 120.0


def print_result(output: dict, trace: list[str]) -> None:
    agents = [key for key in output if key != "final_answer"]
    print("Agents involved:", ", ".join(agents) or "(none)")
    print("\nFINAL ANSWER\n" + "-" * 60)
    print(output.get("final_answer", "(no answer)"))
    print("\nAgent trace:", " -> ".join(trace) or "(none)")


def run_server(query: str) -> None:
    headers = {}
    if token := os.getenv("AGENTX_TOKEN"):
        headers["X-API-Key"] = token

    try:
        with httpx.Client(base_url=BASE_URL, timeout=10.0, headers=headers) as client:
            submitted = client.post("/tasks", json={"input_data": {"query": query}})
            submitted.raise_for_status()
            task_id = submitted.json()["task_id"]
            print(f"Submitted task {task_id}\n")

            deadline = time.time() + TIMEOUT_SECONDS
            while time.time() < deadline:
                status = client.get(f"/tasks/{task_id}").json()
                if status["status"] in ("complete", "failed"):
                    break
                time.sleep(0.25)
            else:
                raise TimeoutError(f"Task {task_id} did not finish in {TIMEOUT_SECONDS}s")

            if status["status"] == "failed":
                raise RuntimeError(f"Task failed: {status['errors']}")

            logs = client.get(f"/logs/{task_id}").json()["logs"]
            trace = [
                entry["agent_id"]
                for entry in logs
                if entry["event"] == "orchestrator.node_enter"
            ]
            print_result(status["output_data"] or {}, trace)
    except httpx.ConnectError as exc:
        script = os.path.relpath(Path(__file__), Path.cwd()).replace("\\", "/")
        raise SystemExit(
            f"Cannot reach the API at {BASE_URL}.\n"
            "Start it in another terminal with:\n"
            "    uvicorn app.main:app --reload\n"
            "or run this demo without a server:\n"
            f'    python {script} --local "{query}"'
        ) from exc


def run_local(query: str) -> None:
    from app.core.logging import configure_logging, get_task_log_store
    from app.memory.store import create_memory_store
    from app.orchestrator.graph import configure_orchestrator, run_workflow
    from scripts.seed_agents import seed_agents

    configure_logging()
    store = create_memory_store()
    orchestrator = configure_orchestrator(seed_agents(store), store)
    response = run_workflow(
        {"task_id": "demo-local", "input_data": {"query": query}},
        orchestrator=orchestrator,
    )
    if response.status == "failed":
        raise SystemExit(f"Task failed: {response.errors}")
    trace = [
        entry.agent_id
        for entry in get_task_log_store().list("demo-local")
        if entry.event == "orchestrator.node_enter"
    ]
    print_result(response.output_data, trace)


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentX demo")
    parser.add_argument("query", nargs="*", help="Legal query to analyse")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Run the workflow in-process (no API server needed)",
    )
    args = parser.parse_args()
    query = " ".join(args.query) or "Analyze this contract for risks: liability is unlimited."

    if args.local:
        run_local(query)
    else:
        run_server(query)


if __name__ == "__main__":
    main()
