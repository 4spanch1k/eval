# Eval

Eval is a reliability-testing product for AI agents. The repository contains a stable Python evaluation engine and a separate browser application foundation.

## Repository architecture

- `src/eval_core/` owns evaluation domain logic and engine behavior.
- `tests/` contains the Python engine test suite.
- `web/` owns browser UI and frontend behavior.
- A future `eval_api` layer will expose explicit operations around `eval_core` over HTTP.

The frontend does not depend on Python implementation details. Future communication between `web` and `eval_core` will use an explicit HTTP API contract; that API is not part of the current foundation milestone.

## Python development

Run from the repository root:

```bash
python3 scripts/lint.py
python3 scripts/typecheck.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m eval_core info
PYTHONPATH=src python3 -m eval_core run-demo
DEEPSEEK_API_KEY=... PYTHONPATH=src python3 -m eval_core run-llm-demo
DEEPSEEK_API_KEY=... PYTHONPATH=src python3 -m eval_core run-agent-demo --scenario status_without_order_number
```

`typecheck.py` is a standard-library type-contract validation: it verifies that public domain and port contracts resolve their type annotations. A full static type checker may be introduced later only if it becomes necessary.

## Web development

The web application uses Next.js, React, TypeScript, the App Router, ESLint, and npm. Run from the repository root:

```bash
cd web
npm install
npm run dev
npm run lint
npm run typecheck
npm run build
```
