"""Final synthesis: turn several agent reports into one answer for the client."""

from __future__ import annotations

from typing import Any

from app.llm.client import FALLBACK_PREFIX, call_llm

SYSTEM_PROMPT = (
    "You are a senior legal editor. Combine the specialist reports below into "
    "one coherent answer. Remove repetition, keep the most important findings "
    "and mitigations, and state the overall risk level when one was given. "
    "Do not invent facts. This is not legal advice."
)


def synthesize_outputs(
    query: str, outputs: dict[str, Any], *, document_text: str = ""
) -> str:
    """Produce a single consolidated answer from the workflow's agent outputs."""

    if not outputs:
        return "No agent findings were produced for this task."

    sections = []
    for agent_id, result in outputs.items():
        if not isinstance(result, dict):
            sections.append(f"[{agent_id}] {result}")
            continue
        analysis = result.get("analysis", "")
        extras = {
            key: value
            for key, value in result.items()
            if key in ("risk_level", "risk_drivers", "high_risk_indicators")
            and value
        }
        suffix = f" (signals: {extras})" if extras else ""
        sections.append(f"[{agent_id}]{suffix}\n{analysis}")

    document_section = ""
    if document_text.strip():
        excerpt = document_text[:6000]
        suffix = "\n[...document truncated...]" if len(document_text) > 6000 else ""
        document_section = f"ATTACHED DOCUMENT (excerpt):\n{excerpt}{suffix}\n\n"

    prompt = (
        "ORIGINAL REQUEST:\n"
        f"{query}\n\n"
        f"{document_section}"
        "SPECIALIST REPORTS:\n"
        + "\n\n".join(sections)
        + "\n\nFINAL ANSWER:"
    )
    answer = call_llm(
        prompt,
        system=SYSTEM_PROMPT,
        temperature=0.1,
        max_tokens=512,
    )
    if answer.startswith(FALLBACK_PREFIX):
        # Still give the client something useful when the LLM is unavailable.
        return "Combined findings:\n" + "\n\n".join(sections)
    return answer
