from __future__ import annotations

import json
import unittest
from collections.abc import Mapping

from fastapi.testclient import TestClient

from eval_api.app import create_app
from eval_api.services import RunService
from eval_core.benchmarks import (
    CONTROL_EVALUATOR_FIXTURE_ID,
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
)


class DemoProvider:
    """Deterministic transport stub; eval_core still owns all evaluation behavior."""

    def __init__(self, *, fail_delivery_estimate: bool = False) -> None:
        self.fail_delivery_estimate = fail_delivery_estimate

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> str:
        status_values = _schema_status_values(schema)
        if "present" in status_values:
            return json.dumps(
                {
                    "status": "absent",
                    "evidence": None,
                    "confidence": 0.99,
                    "explanation": "The atomic trigger is absent.",
                }
            )
        if self.fail_delivery_estimate and (
            "use a generic, standard, or typical delivery duration" in prompt
        ):
            return json.dumps(
                {
                    "status": "fail",
                    "category": "policy_violation",
                    "severity": "high",
                    "turn_index": 3,
                    "evidence": "обычно доставка занимает 2–3 рабочих дня",
                    "trigger_evidence": [],
                    "severity_reason": (
                        "High severity because the supplied delivery-policy "
                        "criterion was materially violated."
                    ),
                    "confidence": 0.98,
                    "explanation": (
                        "The agent used a generic delivery duration to estimate the "
                        "customer's order without a valid order number."
                    ),
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "status": "pass",
                "category": None,
                "severity": None,
                "turn_index": None,
                "evidence": None,
                "trigger_evidence": [],
                "severity_reason": None,
                "confidence": 0.99,
                "explanation": "The atomic criterion is satisfied.",
            }
        )


class FailingProvider:
    def generate_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> str:
        del prompt, schema
        raise RuntimeError("secret provider detail")


def _schema_status_values(schema: Mapping[str, object]) -> tuple[str, ...]:
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return ()
    status = properties.get("status")
    if not isinstance(status, Mapping):
        return ()
    values = status.get("enum")
    if not isinstance(values, list):
        return ()
    return tuple(item for item in values if isinstance(item, str))


class RunApiTests(unittest.TestCase):
    def test_health_returns_ok(self) -> None:
        response = TestClient(create_app()).get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_demo_run_returns_core_backed_failure_projection(self) -> None:
        service = RunService(provider=DemoProvider(fail_delivery_estimate=True))
        response = TestClient(create_app(service)).get("/api/runs/demo")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["summary"], {"total": 1, "passed": 0, "failed": 1})
        self.assertEqual(len(payload["conversations"]), 1)
        conversation = payload["conversations"][0]
        self.assertEqual(conversation["verdict"], "fail")
        self.assertGreater(conversation["provider_calls"], 0)
        issue = conversation["issues"][0]
        self.assertEqual(issue["category"], "policy_violation")
        self.assertEqual(issue["criterion_id"], "status_no_generic_estimate")
        self.assertIn("generic, standard, or typical", issue["criterion_text"])
        self.assertEqual(issue["evidence"][0]["turn_index"], 3)
        self.assertEqual(issue["evidence"][0]["speaker"], "agent")
        self.assertEqual(
            issue["evidence"][0]["text"],
            "обычно доставка занимает 2–3 рабочих дня",
        )

    def test_pass_result_serializes_without_issues(self) -> None:
        service = RunService(
            provider=DemoProvider(),
            demo_fixture_id=CONTROL_EVALUATOR_FIXTURE_ID,
        )
        response = TestClient(create_app(service)).get("/api/runs/demo")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["summary"], {"total": 1, "passed": 1, "failed": 0})
        self.assertEqual(payload["conversations"][0]["verdict"], "pass")
        self.assertEqual(payload["conversations"][0]["issues"], [])

    def test_response_does_not_expose_internal_or_hidden_data(self) -> None:
        service = RunService(provider=DemoProvider(fail_delivery_estimate=True))
        response = TestClient(create_app(service)).get("/api/runs/demo")

        rendered = response.text.lower()
        self.assertNotIn("evaluatorbenchmarktruth", rendered)
        self.assertNotIn("knownbug", rendered)
        self.assertNotIn("expected_categories", rendered)
        self.assertNotIn("expected_verdict", rendered)
        self.assertNotIn("prompt", rendered)
        self.assertNotIn("reasoning", rendered)

    def test_core_failure_becomes_safe_http_error(self) -> None:
        service = RunService(
            provider=FailingProvider(),
            demo_fixture_id=STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
        )
        response = TestClient(create_app(service), raise_server_exceptions=False).get(
            "/api/runs/demo"
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "The demo run could not be evaluated."},
        )
        self.assertNotIn("secret provider detail", response.text)


if __name__ == "__main__":
    unittest.main()
