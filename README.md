# Eval Core

Headless Python core for Eval. This repository contains the product domain and future integration ports; it does not contain a landing page, frontend/dashboard, HTTP API, LLM integration, or conversation runner.

## Milestone 2

The current milestone provides an in-memory loop: `LLM SyntheticTester → deterministic DummyAgent → Conversation → Transcript`. The tester receives only persona, goal, language, tone, behavioral constraints and transcript; it never receives the evaluation-only expected or forbidden behavior data. `max_turns` is the number of complete tester-to-agent cycles.

`run-llm-demo` uses DeepSeek V4 Flash through its OpenAI-compatible chat-completions API and Python's standard library. It is the only command that makes a network call, and it requires `DEEPSEEK_API_KEY` in the environment. No runtime dependencies, persistence, evaluator, or voice integration are included.

## Local checks

Run from the repository root:

```bash
python3 scripts/lint.py
python3 scripts/typecheck.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m eval_core info
PYTHONPATH=src python3 -m eval_core run-demo
DEEPSEEK_API_KEY=... PYTHONPATH=src python3 -m eval_core run-llm-demo
```

`typecheck.py` is a standard-library type-contract validation: it verifies that public domain and port contracts resolve their type annotations. A full static type checker may be introduced later only if it becomes necessary.
