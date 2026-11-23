"""Final answer synthesis and its offline fallback."""

from app.orchestrator import synthesis


def test_synthesis_combines_agent_reports(monkeypatch):
    monkeypatch.setattr(
        synthesis,
        "call_llm",
        lambda prompt, **kwargs: "One coherent answer.",
    )
    result = synthesis.synthesize_outputs(
        "review contract",
        {
            "contract_review": {"analysis": "Clause 4 is risky."},
            "risk_analysis": {"analysis": "Exposure is high.", "risk_level": "high"},
        },
    )
    assert result == "One coherent answer."


def test_synthesis_falls_back_when_llm_unavailable(monkeypatch):
    monkeypatch.setattr(
        synthesis,
        "call_llm",
        lambda prompt, **kwargs: synthesis.FALLBACK_PREFIX + " unavailable",
    )
    result = synthesis.synthesize_outputs(
        "review contract",
        {"contract_review": {"analysis": "Clause 4 is risky."}},
    )
    assert result.startswith("Combined findings:")
    assert "Clause 4 is risky." in result


def test_synthesis_with_no_outputs():
    assert "No agent findings" in synthesis.synthesize_outputs("query", {})
