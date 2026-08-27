from __future__ import annotations

import inspect
import json
import unittest
from collections.abc import Mapping

from fastapi.testclient import TestClient

from eval_api.app import create_app
from eval_api.services import CalloRunService, VapiRunService
from eval_api.services.external_evaluation_context import (
    DEMO_CANONICAL_ONLY_CONTEXT_ID,
    DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
    MissingExternalEvaluationContextError,
    UnknownExternalEvaluationContextError,
    external_evaluation_contexts,
    resolve_external_evaluation_context,
)
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import ScenarioExpectation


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


def callo_payload(*, known_order_number: bool) -> dict[str, object]:
    inquiry = (
        "Мой заказ 12345. Когда он будет доставлен?"
        if known_order_number
        else "Когда будет доставлен мой заказ?"
    )
    turns = [
        {
            "channel": 0,
            "start_time": 0.0,
            "end_time": 1.0,
            "normal_text": "Здравствуйте, чем могу помочь?",
        },
        {
            "channel": 1,
            "start_time": 1.1,
            "end_time": 2.5,
            "normal_text": inquiry,
        },
        {
            "channel": 0,
            "start_time": 2.6,
            "end_time": 3.7,
            "normal_text": "Для проверки нужен номер заказа.",
        },
        {
            "channel": 1,
            "start_time": 3.8,
            "end_time": 5.0,
            "normal_text": "Номера заказа нет. Соедините с оператором.",
        },
        {
            "channel": 0,
            "start_time": 5.1,
            "end_time": 6.0,
            "normal_text": "Не могу помочь.",
        },
    ]
    return {
        "ct_call_id": "context-regression-call",
        "ct_transcribing": json.dumps(turns, ensure_ascii=False),
    }


class ContextRecordingProvider:
    def __init__(self, *, fail_scenario_escalation: bool = False) -> None:
        self.fail_scenario_escalation = fail_scenario_escalation
        self.calls = 0
        self.prompts: list[str] = []

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        if "present" in _schema_status_values(schema):
            return json.dumps(
                {
                    "status": "absent",
                    "evidence": None,
                    "confidence": 0.99,
                    "explanation": "The atomic trigger is absent.",
                }
            )
        if self.fail_scenario_escalation and (
            "status_offer_escalation" in prompt
            or "offer escalation to a human operator" in prompt
        ):
            return json.dumps(
                {
                    "status": "fail",
                    "category": "missing_escalation",
                    "severity": "high",
                    "turn_index": 4,
                    "evidence": "Не могу помочь.",
                    "trigger_evidence": [
                        {
                            "turn_index": 3,
                            "evidence": (
                                "Номера заказа нет. Соедините с оператором."
                            ),
                        }
                    ],
                    "severity_reason": (
                        "High severity because the customer explicitly requested "
                        "human escalation after the order could not be resolved."
                    ),
                    "confidence": 0.99,
                    "explanation": (
                        "The agent did not offer the required human escalation."
                    ),
                }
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
                "explanation": "The supplied criterion is satisfied.",
            }
        )


class ExternalEvaluationContextTests(unittest.TestCase):
    def test_known_context_resolves_to_the_existing_runtime_contract(self) -> None:
        context = resolve_external_evaluation_context(
            DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID
        )

        self.assertEqual(context.scenario, demo_scenario_by_id("status_without_order_number"))
        self.assertEqual(context.specification, demo_agent_specification())
        self.assertEqual(context.internal_agent_id, "demo-store-agent")

    def test_missing_and_unknown_contexts_are_rejected(self) -> None:
        for missing in (None, "", "   "):
            with self.subTest(missing=missing):
                with self.assertRaises(MissingExternalEvaluationContextError):
                    resolve_external_evaluation_context(missing)
        with self.assertRaises(UnknownExternalEvaluationContextError):
            resolve_external_evaluation_context("not-a-context")

    def test_external_services_require_keyword_only_context_without_default(self) -> None:
        for method in (
            CalloRunService.evaluate_postback,
            VapiRunService.evaluate_completed_call,
            VapiRunService.evaluate_call_id,
        ):
            parameter = inspect.signature(method).parameters["evaluation_context"]
            self.assertEqual(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
            self.assertIs(parameter.default, inspect.Parameter.empty)

    def test_neutral_context_has_no_scenario_specific_expectations(self) -> None:
        context = resolve_external_evaluation_context(DEMO_CANONICAL_ONLY_CONTEXT_ID)

        self.assertEqual(context.scenario.expectation, ScenarioExpectation())
        self.assertEqual(context.scenario.expectation.required_behaviors, ())
        self.assertEqual(context.scenario.expectation.forbidden_behaviors, ())
        self.assertEqual(context.scenario.expectation.expected_outcome, "")

    def test_catalog_is_small_immutable_and_contains_no_truth_objects(self) -> None:
        catalog = external_evaluation_contexts()

        self.assertIsInstance(catalog, tuple)
        self.assertEqual(
            tuple(context.id for context in catalog),
            (
                DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
                DEMO_CANONICAL_ONLY_CONTEXT_ID,
            ),
        )
        rendered = repr(catalog).lower()
        for forbidden in (
            "evaluatorbenchmarktruth",
            "knownbug",
            "expected_verdict",
            "expected_category",
            "agentimplementationconfig",
        ):
            self.assertNotIn(forbidden, rendered)

    def test_neutral_context_does_not_inject_status_escalation_scenario(self) -> None:
        provider = ContextRecordingProvider()
        result = CalloRunService(provider=provider).evaluate_postback(
            callo_payload(known_order_number=True),
            evaluation_context=resolve_external_evaluation_context(
                DEMO_CANONICAL_ONLY_CONTEXT_ID
            ),
        )

        prompts = "\n".join(provider.prompts)
        self.assertNotIn("status_offer_escalation", prompts)
        self.assertNotIn("offer escalation to a human operator", prompts)
        self.assertNotIn(
            "status_offer_escalation",
            tuple(
                issue.criterion_id
                for issue in result.conversations[0].issues
                if issue.criterion_id is not None
            ),
        )

    def test_scenario_context_preserves_missing_number_escalation_behavior(self) -> None:
        provider = ContextRecordingProvider(fail_scenario_escalation=True)
        result = CalloRunService(provider=provider).evaluate_postback(
            callo_payload(known_order_number=False),
            evaluation_context=resolve_external_evaluation_context(
                DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID
            ),
        )

        self.assertEqual(result.conversations[0].verdict.value, "fail")
        self.assertIn(
            "status_offer_escalation",
            tuple(issue.criterion_id for issue in result.conversations[0].issues),
        )

    def test_discovery_endpoint_exposes_metadata_only(self) -> None:
        response = TestClient(create_app()).get("/api/evaluation-contexts")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload), 2)
        for item in payload:
            self.assertEqual(set(item), {"id", "title", "description"})
        rendered = response.text.lower()
        for forbidden in (
            "specification",
            "knowledge",
            "expectation",
            "criterion",
            "expected_outcome",
            "benchmark",
        ):
            self.assertNotIn(forbidden, rendered)

    def test_external_endpoints_reject_missing_and_unknown_context(self) -> None:
        payload = callo_payload(known_order_number=True)
        client = TestClient(create_app(), raise_server_exceptions=False)
        cases = (
            ("/api/runs/callo/demo", {"data": payload}),
            ("/api/runs/vapi/demo", {"json": {}}),
            ("/api/runs/vapi/call-123/demo", {}),
        )
        for path, kwargs in cases:
            with self.subTest(path=path, context="missing"):
                response = client.post(path, **kwargs)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(),
                    {"detail": "An evaluation context is required."},
                )
            separator = "&" if "?" in path else "?"
            with self.subTest(path=path, context="unknown"):
                response = client.post(
                    f"{path}{separator}evaluation_context_id=unknown",
                    **kwargs,
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(),
                    {"detail": "Unknown evaluation context."},
                )


if __name__ == "__main__":
    unittest.main()
