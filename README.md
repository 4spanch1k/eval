# Eval

Eval is a reliability-testing product for AI agents. The repository contains a stable Python evaluation engine and a separate browser application foundation.

## Repository architecture

- `src/eval_core/` owns evaluation domain logic and engine behavior.
- `tests/` contains the Python engine test suite.
- `web/` owns browser UI and frontend behavior.
- `src/eval_api/` is a thin HTTP/application layer over `eval_core`.

The frontend does not depend on Python implementation details. Communication between `web` and `eval_core` uses explicit HTTP API contracts owned by `eval_api`.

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

## API development

Install the project with its test dependencies, then start the local API from the repository root:

```bash
python3 -m pip install -e '.[test]'
PYTHONPATH=src uvicorn eval_api.app:app --reload --port 8000
```

The first development endpoints are:

```text
GET http://localhost:8000/health
GET http://localhost:8000/api/runs/demo
GET http://localhost:8000/api/evaluation-contexts
POST http://localhost:8000/api/runs/vapi/demo?evaluation_context_id={context_id}
POST http://localhost:8000/api/runs/vapi/{call_id}/demo?evaluation_context_id={context_id}
POST http://localhost:8000/api/runs/callo/demo?evaluation_context_id={context_id}
```

`/api/runs/demo` evaluates one frozen public transcript through `eval_core`. Set `DEEPSEEK_API_KEY` before calling it; automated tests replace the provider and never access the network.

External Callo and Vapi evaluations require an explicit evaluation context. The context determines which agent contract and scenario rules apply to the imported call; Eval does not infer it from the transcript or provider. `GET /api/evaluation-contexts` exposes the available IDs and their public descriptions without returning specification or scenario internals.

The Vapi route is a development completed-call ingestion endpoint, not a webhook or production Vapi integration. It accepts an already-obtained completed-call JSON payload and evaluates the normalized public transcript using the selected application-owned context:

```bash
curl -X POST \
  'http://127.0.0.1:8000/api/runs/vapi/demo?evaluation_context_id=demo-canonical-only' \
  -H 'Content-Type: application/json' \
  --data @tests/ingestion/fixtures/vapi_completed_call.json
```

Conversation IDs use `external:vapi:{external_id}` and run IDs use `run:external:vapi:{external_id}`. Provider agent IDs do not replace Eval's application-owned internal agent ID.

To fetch and evaluate one already existing Vapi call by ID, configure the private server-side key and call the development endpoint:

```bash
export VAPI_API_KEY=...
curl -X POST \
  'http://127.0.0.1:8000/api/runs/vapi/<CALL_ID>/demo?evaluation_context_id=demo-canonical-only'
```

This endpoint fetches an existing call; it does not create calls, poll Vapi, or select an evaluation context automatically.

The Callo endpoint accepts an already completed successful-call postback using
the verified `application/x-www-form-urlencoded` fields and evaluates it with
the explicitly selected development context:

```bash
curl -X POST \
  'http://127.0.0.1:8000/api/runs/callo/demo?evaluation_context_id=demo-canonical-only' \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'ct_call_id=260825000000001' \
  --data-urlencode 'ct_transcribing=[{"channel":0,"start_time":0,"end_time":1.5,"normal_text":"Здравствуйте"},{"channel":1,"start_time":1.7,"end_time":3.2,"normal_text":"Где мой заказ?"}]'
```

For a configured Callo postback, keep the context ID as a static campaign-level
query parameter alongside Callo's provider variables:

```text
/api/runs/callo/demo?evaluation_context_id=demo-canonical-only&ct_call_id={ct_call_id}&ct_transcribing={ct_transcribing}
```

This is a development-only endpoint. Webhook authentication/signature
verification is not implemented, so it must not be exposed publicly as
production infrastructure.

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
