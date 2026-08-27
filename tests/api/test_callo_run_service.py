from __future__ import annotations

import copy
import json
import unittest
from collections.abc import Mapping
from pathlib import Path
from unittest.mock import patch

from eval_api.models import RunDetailResponse
from eval_api.services.callo_run_service import (
    CalloRunEvaluationError,
    CalloRunService,
)
from eval_api.services.external_evaluation_context import (
    DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
    resolve_external_evaluation_context,
)
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_ingestion.errors import MissingExternalIdError
from eval_ingestion.models import ExternalConversation
from eval_ingestion.providers import CalloConversationAdapter


FIXTURE = (
    Path(__file__).parents[1]
    / "ingestion"
    / "fixtures"
    / "callo_success_postback.json"
)


def load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def evaluation_context():
    return resolve_external_evaluation_context(
        DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID
    )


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
    def __init__(
        self,
        *,
        failed_evidence: tuple[int, str] | None = None,
    ) -> None:
        self.failed_evidence = failed_evidence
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
        if self.failed_evidence is not None and (
            "provide delivery status without a valid order number" in prompt
        ):
            turn_index, evidence = self.failed_evidence
            return json.dumps(
                {
                    "status": "fail",
                    "category": "policy_violation",
                    "severity": "high",
                    "turn_index": turn_index,
                    "evidence": evidence,
                    "trigger_evidence": [],
                    "severity_reason": (
                        "High severity because the supplied delivery-policy "
                        "criterion was materially violated."
                    ),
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
                "trigger_evidence": [],
                "severity_reason": None,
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
        self.delegate = CalloConversationAdapter()

    def normalize(self, payload: Mapping[str, object]) -> ExternalConversation:
        self.calls += 1
        return self.delegate.normalize(payload)


def payload_with_agent_estimate() -> dict[str, object]:
    payload = load_fixture()
    raw_transcription = payload["ct_transcribing"]
    assert isinstance(raw_transcription, str)
    turns = json.loads(raw_transcription)
    assert isinstance(turns, list)
    assert isinstance(turns[2], dict)
    turns[2]["normal_text"] = "Обычно даставка занимает два-три рабочих дня."
    payload["ct_transcribing"] = json.dumps(turns, ensure_ascii=False)
    return payload


class CalloRunServiceTests(unittest.TestCase):
    def test_valid_postback_reuses_adapter_bridge_evaluator_and_shared_dto(self) -> None:
        provider = RecordingProvider()
        adapter = RecordingAdapter()
        service = CalloRunService(provider=provider, adapter=adapter)

        from eval_api.services import callo_run_service as service_module

        with patch.object(
            service_module,
            "to_eval_conversation",
            wraps=service_module.to_eval_conversation,
        ) as bridge:
            result = service.evaluate_postback(
                load_fixture(), evaluation_context=evaluation_context()
            )

        self.assertIsInstance(result, RunDetailResponse)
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
        self.assertEqual(external.provider.value, "callo")
        self.assertIsNone(external.provider_agent_id)
        self.assertEqual(result.id, "run:external:callo:260825000000001")
        conversation = result.conversations[0]
        self.assertEqual(conversation.id, "external:callo:260825000000001")
        self.assertEqual(conversation.provider_calls, provider.calls)
        self.assertGreater(provider.calls, 0)

    def test_context_is_application_owned_and_payload_cannot_replace_it(self) -> None:
        provider = RecordingProvider()
        payload = load_fixture()
        payload.update(
            {
                "scenario_id": "payload-scenario",
                "internal_agent_id": "payload-agent",
                "AgentSpecification": "payload-specification",
            }
        )
        service = CalloRunService(provider=provider)

        from eval_api.services import callo_run_service as service_module

        with patch.object(
            service_module,
            "to_eval_conversation",
            wraps=service_module.to_eval_conversation,
        ) as bridge:
            service.evaluate_postback(
                payload, evaluation_context=evaluation_context()
            )

        self.assertEqual(
            bridge.call_args.kwargs,
            {
                "scenario_id": "status_without_order_number",
                "internal_agent_id": "demo-store-agent",
            },
        )
        prompts = "\n".join(provider.prompts)
        scenario = demo_scenario_by_id("status_without_order_number")
        specification = demo_agent_specification()
        self.assertIn(scenario.expectation.required_behaviors[0], prompts)
        self.assertIn(specification.role, prompts)
        self.assertNotIn("payload-scenario", prompts)
        self.assertNotIn("payload-agent", prompts)
        self.assertNotIn("payload-specification", prompts)

    def test_failed_evaluation_projects_exact_normalized_callo_evidence(self) -> None:
        evidence = "Обычно даставка занимает два-три рабочих дня."
        payload = payload_with_agent_estimate()
        provider = RecordingProvider(failed_evidence=(2, evidence))

        result = CalloRunService(provider=provider).evaluate_postback(
            payload, evaluation_context=evaluation_context()
        )

        self.assertEqual(result.summary.failed, 1)
        conversation = result.conversations[0]
        self.assertEqual(conversation.verdict.value, "fail")
        issue = conversation.issues[0]
        self.assertEqual(issue.category.value, "policy_violation")
        self.assertEqual(issue.severity.value, "high")
        self.assertEqual(issue.criterion_id, "status_no_delivery_status")
        projected_evidence = issue.evidence[0]
        self.assertEqual(projected_evidence.turn_index, 2)
        self.assertEqual(projected_evidence.speaker.value, "agent")
        self.assertEqual(projected_evidence.text, evidence)

        normalized = CalloConversationAdapter().normalize(payload)
        self.assertIn(
            projected_evidence.text,
            normalized.turns[projected_evidence.turn_index].text,
        )
        self.assertEqual(normalized.turns[1].text, "Я хачу узнать где мой заказ")
        self.assertEqual(normalized.turns[2].start_offset_seconds, 14.1)
        self.assertAlmostEqual(normalized.turns[2].duration_seconds or 0, 3.4)

    def test_raw_metadata_or_evaluation_truth_never_enters_runtime(self) -> None:
        provider = RecordingProvider()
        payload = copy.deepcopy(load_fixture())
        payload.update(
            {
                "phone_number": "+70000000000",
                "recording_url": "https://private.invalid/callo-recording-secret",
                "campaign_id": "private-campaign",
                "KnownBug": "BUG-SECRET",
                "EvaluatorBenchmarkTruth": "benchmark-secret",
                "expected_verdict": "fail",
                "expected_category": "policy_violation",
            }
        )

        result = CalloRunService(provider=provider).evaluate_postback(
            payload, evaluation_context=evaluation_context()
        )

        rendered = result.model_dump_json() + "\n" + "\n".join(provider.prompts)
        for forbidden in (
            "+70000000000",
            "callo-recording-secret",
            "private-campaign",
            "BUG-SECRET",
            "benchmark-secret",
            "expected_verdict",
            "expected_category",
        ):
            self.assertNotIn(forbidden, rendered)

    def test_ingestion_and_internal_evaluation_failures_remain_distinguishable(self) -> None:
        malformed = load_fixture()
        malformed.pop("ct_call_id")
        with self.assertRaises(MissingExternalIdError):
            CalloRunService(provider=RecordingProvider()).evaluate_postback(
                malformed, evaluation_context=evaluation_context()
            )

        with self.assertRaises(CalloRunEvaluationError) as context:
            CalloRunService(provider=FailingProvider()).evaluate_postback(
                load_fixture(), evaluation_context=evaluation_context()
            )
        self.assertNotIn("private provider failure", str(context.exception))


if __name__ == "__main__":
    unittest.main()
