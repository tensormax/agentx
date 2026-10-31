# Stage 3 — Base Agent + First Concrete Agent

## Goal
Prove a single agent can reason over an LLM and read/write its own memory — standalone, with no orchestrator involved yet.

## Files to create
```
app/llm/client.py
app/agents/base.py
app/agents/contract_review.py
```

## What to build
- `llm/client.py`: thin wrapper around OpenRouter, using the OpenAI-compatible client pointed at OpenRouter's base URL instead of OpenAI's:
  ```python
  from openai import OpenAI

  client = OpenAI(
      base_url="https://openrouter.ai/api/v1",
      api_key=settings.OPENROUTER_API_KEY,
  )
  ```
  One function, `call_llm(prompt, **kwargs)`, passing `model=settings.OPENROUTER_MODEL` (e.g. `"openai/gpt-4o-mini"` or any OpenRouter-supported model string) on each call, with try/except and basic retry (exponential backoff) — per the LLD's error handling table. Everything downstream (agents, orchestrator) keeps calling `call_llm()` exactly as before — this swap is fully contained to this one file.
- `agents/base.py`: `LegalAgent` abstract base class with:
  - `__init__(self, agent_id, memory_store)`
  - `process_input(self, context) -> AgentResponse` (abstract)
  - shared helper `_load_memory()` / `_save_memory()` calling into the injected `MemoryStore`
- `agents/contract_review.py`: `ContractReviewAgent(LegalAgent)` — implements `process_input()` by building a legal-domain prompt, calling `llm/client.py`, saving the result to memory, returning an `AgentResponse`.

## Agent behavior at this stage
This is where the first real agent exists. It should be fully testable in isolation:
```python
agent = ContractReviewAgent(agent_id="contract_review", memory_store=InMemoryStore())
response = agent.process_input({"query": "Analyze contract X for risks"})
```
No FastAPI, no LangGraph — just a Python object you can call directly in a script or test.

## Definition of done
- `ContractReviewAgent.process_input()` returns a well-formed `AgentResponse` (task_id, output_data, status, errors).
- A second call for the same `conversation_id` shows the agent recalling prior context from memory.
- LLM failures degrade gracefully (fallback response, not a crash) per NFR/error-handling requirements.
