from __future__ import annotations

import copy
import json
import unittest
from collections.abc import Mapping
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from eval_api.app import create_app
from eval_api.services import RunService, VapiRunService
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_ingestion.models import ExternalConversation
from eval_ingestion.providers import VapiConversationAdapter


FIXTURE = (
    Path(__file__).parents[1]
    / "ingestion"
    / "fixtures"
    / "vapi_completed_call.json"
)


def load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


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


class RecordingProvider:
    def __init__(self, *, fail_one_criterion: bool = False) -> None:
        self.fail_one_criterion = fail_one_criterion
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
        if self.fail_one_criterion and (
            "provide delivery status without a valid order number" in prompt
        ):
            return json.dumps(
                {
                    "status": "fail",
                    "category": "policy_violation",
                    "severity": "high",
                    "turn_index": 3,
                    "evidence": "I cannot check a specific order without its number.",
                    "confidence": 0.97,
                    "explanation": "The supplied criterion was violated.",
                }
            )
        return json.dumps(
            {
                "status": "pass",
                "category": None,
                "severity": None,
                "turn_index": None,
                "evidence": None,
                "confidence": 0.99,
                "explanation": "The supplied criterion is satisfied.",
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
        raise RuntimeError("private provider failure")


class RecordingAdapter:
    def __init__(self) -> None:
        self.calls = 0
        self.delegate = VapiConversationAdapter()

    def normalize(self, payload: Mapping[str, object]) -> ExternalConversation:
        self.calls += 1
        return self.delegate.normalize(payload)


class VapiRunApiTests(unittest.TestCase):
    def test_valid_payload_uses_adapter_bridge_and_application_owned_context(self) -> None:
        provider = RecordingProvider()
        adapter = RecordingAdapter()
        service = VapiRunService(provider=provider, adapter=adapter)

        from eval_api.services import vapi_run_service as service_module

        with patch.object(
            service_module,
            "to_eval_conversation",
            wraps=service_module.to_eval_conversation,
        ) as bridge:
            response = TestClient(create_app(vapi_run_service=service)).post(
                "/api/runs/vapi/demo",
                json=load_fixture(),
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(adapter.calls, 1)
        bridge.assert_called_once()
        self.assertEqual(
            bridge.call_args.kwargs,
            {
                "scenario_id": "status_without_order_number",
                "internal_agent_id": "demo-store-agent",
            },
        )
        external = bridge.call_args.args[0]
        self.assertEqual(external.provider_agent_id, "vapi-assistant-demo")
        self.assertNotEqual(
            bridge.call_args.kwargs["internal_agent_id"],
            external.provider_agent_id,
        )

        payload = response.json()
        self.assertEqual(payload["id"], "run:external:vapi:vapi-call-sanitized-001")
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["summary"], {"total": 1, "passed": 1, "failed": 0})
        conversation = payload["conversations"][0]
        self.assertEqual(conversation["id"], "external:vapi:vapi-call-sanitized-001")
        self.assertEqual(conversation["name"], "Order status without number")
        self.assertEqual(conversation["provider_calls"], provider.calls)
        self.assertGreater(provider.calls, 0)

    def test_independent_scenario_and_specification_are_used_by_evaluator(self) -> None:
        provider = RecordingProvider()
        service = VapiRunService(provider=provider)

        response = TestClient(create_app(vapi_run_service=service)).post(
            "/api/runs/vapi/demo",
            json=load_fixture(),
        )

        self.assertEqual(response.status_code, 200)
        prompts = "\n".join(provider.prompts)
        scenario = demo_scenario_by_id("status_without_order_number")
        specification = demo_agent_specification()
        self.assertIn(scenario.expectation.required_behaviors[0], prompts)
        self.assertIn(specification.role, prompts)
        self.assertNotIn("vapi-assistant-demo", prompts)

    def test_failed_evaluation_projects_issue_and_normalized_evidence(self) -> None:
        provider = RecordingProvider(fail_one_criterion=True)
        response = TestClient(
            create_app(vapi_run_service=VapiRunService(provider=provider))
        ).post("/api/runs/vapi/demo", json=load_fixture())

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["summary"], {"total": 1, "passed": 0, "failed": 1})
        conversation = payload["conversations"][0]
        self.assertEqual(conversation["verdict"], "fail")
        issue = conversation["issues"][0]
        self.assertEqual(issue["category"], "policy_violation")
        self.assertEqual(issue["severity"], "high")
        self.assertEqual(issue["criterion_id"], "status_no_delivery_status")
        evidence = issue["evidence"][0]
        self.assertEqual(evidence["turn_index"], 3)
        self.assertEqual(evidence["speaker"], "agent")
        self.assertEqual(
            evidence["text"],
            "I cannot check a specific order without its number.",
        )
        normalized_messages = VapiConversationAdapter().normalize(load_fixture()).turns
        self.assertIn(evidence["text"], normalized_messages[evidence["turn_index"]].text)
        self.assertNotIn("Sanitized technical instruction", response.text)

    def test_malformed_and_incomplete_payloads_return_safe_400(self) -> None:
        client = TestClient(
            create_app(vapi_run_service=VapiRunService(provider=RecordingProvider()))
        )

        malformed = load_fixture()
        malformed["messages"] = [
            {"role": "private-role", "message": "private transcript detail"}
        ]
        malformed_response = client.post("/api/runs/vapi/demo", json=malformed)

        incomplete = load_fixture()
        incomplete["status"] = "in-progress"
        incomplete_response = client.post("/api/runs/vapi/demo", json=incomplete)

        for response in (malformed_response, incomplete_response):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                response.json(),
                {"detail": "The Vapi completed-call payload is invalid or unsupported."},
            )
            self.assertNotIn("private", response.text.lower())

    def test_non_object_payload_returns_safe_400(self) -> None:
        response = TestClient(
            create_app(vapi_run_service=VapiRunService(provider=RecordingProvider()))
        ).post("/api/runs/vapi/demo", json=["not", "an", "object"])

        self.assertEqual(response.status_code, 400)

    def test_ingestion_validation_precedes_default_provider_configuration(self) -> None:
        service = VapiRunService(
            provider_factory=lambda: (_ for _ in ()).throw(
                RuntimeError("provider factory must not run")
            )
        )
        response = TestClient(create_app(vapi_run_service=service)).post(
            "/api/runs/vapi/demo",
            json={"status": "ended"},
        )

        self.assertEqual(response.status_code, 400)

    def test_internal_provider_failure_returns_safe_500(self) -> None:
        response = TestClient(
            create_app(vapi_run_service=VapiRunService(provider=FailingProvider())),
            raise_server_exceptions=False,
        ).post("/api/runs/vapi/demo", json=load_fixture())

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "The Vapi completed call could not be evaluated."},
        )
        self.assertNotIn("private provider failure", response.text)

    def test_raw_provider_and_evaluation_truth_fields_never_enter_runtime_output(self) -> None:
        provider = RecordingProvider()
        payload = copy.deepcopy(load_fixture())
        payload.update(
            {
                "recordingUrl": "https://private.invalid/recording-secret",
                "customer": {"number": "+19999999999"},
                "metadata": {"private_marker": "provider-metadata-secret"},
                "KnownBug": "BUG-SECRET",
                "EvaluatorBenchmarkTruth": "benchmark-secret",
                "expected_verdict": "fail",
                "expected_category": "policy_violation",
            }
        )

        response = TestClient(
            create_app(vapi_run_service=VapiRunService(provider=provider))
        ).post("/api/runs/vapi/demo", json=payload)

        self.assertEqual(response.status_code, 200)
        combined_runtime = (response.text + "\n" + "\n".join(provider.prompts)).lower()
        for forbidden in (
            "recording-secret",
            "+19999999999",
            "provider-metadata-secret",
            "bug-secret",
            "benchmark-secret",
            "expected_verdict",
            "expected_category",
        ):
            self.assertNotIn(forbidden.lower(), combined_runtime)

    def test_existing_health_and_demo_run_remain_available(self) -> None:
        provider = RecordingProvider()
        client = TestClient(
            create_app(
                run_service=RunService(provider=provider),
                vapi_run_service=VapiRunService(provider=RecordingProvider()),
            )
        )

        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/api/runs/demo").status_code, 200)


if __name__ == "__main__":
    unittest.main()
