# Eval Core

Headless Python core for Eval. This repository contains the product domain and future integration ports; it does not contain a landing page, frontend/dashboard, HTTP API, LLM integration, or conversation runner.

## Milestone 0

The current milestone provides immutable domain models, `typing.Protocol` interfaces, and a CLI skeleton. It intentionally has no runtime dependencies.

## Local checks

Run from the repository root:

```bash
python3 scripts/lint.py
python3 scripts/typecheck.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m eval_core info
```

`typecheck.py` is a standard-library type-contract validation: it verifies that public domain and port contracts resolve their type annotations. A full static type checker may be introduced later only if it becomes necessary.
