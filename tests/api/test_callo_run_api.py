from __future__ import annotations

import json
import unittest
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlencode

from fastapi.testclient import TestClient

from eval_api.app import CALLO_POSTBACK_MAX_BYTES, create_app
from eval_api.models import RunDetailResponse, RunStatus, RunSummaryResponse
from eval_api.services import CalloRunService
from eval_api.services.callo_run_service import CalloRunEvaluationError
from eval_api.services.external_evaluation_context import (
    DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
    ExternalEvaluationContext,
)


FIXTURE = (
    Path(__file__).parents[1]
    / "ingestion"
    / "fixtures"
    / "callo_success_postback.json"
)
FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
CALLO_URL = (
    "/api/runs/callo/demo?evaluation_context_id="
    f"{DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID}"
)


def with_context(params):
    if isinstance(params, dict):
        return {
            "evaluation_context_id": DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
            **params,
        }
    return [
        ("evaluation_context_id", DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID),
        *params,
    ]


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


class PassProvider:
    def __init__(self) -> None:
        self.calls = 0

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> str:
        del prompt
        self.calls += 1
        if "present" in _schema_status_values(schema):
            return json.dumps(
                {
                    "status": "absent",
                    "evidence": None,
                    "confidence": 0.99,
                    "explanation": "The atomic trigger is absent.",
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


class RecordingCalloService:
    def __init__(self) -> None:
        self.payloads: list[Mapping[str, object]] = []
        self.contexts: list[ExternalEvaluationContext] = []

    def evaluate_postback(
        self,
        payload: Mapping[str, object],
        *,
        evaluation_context: ExternalEvaluationContext,
    ) -> RunDetailResponse:
        self.payloads.append(payload)
        self.contexts.append(evaluation_context)
        return RunDetailResponse(
            id="run:external:callo:recorded",
            status=RunStatus.COMPLETED,
            summary=RunSummaryResponse(total=0, passed=0, failed=0),
            conversations=(),
        )


class CalloRunApiTests(unittest.TestCase):
    def test_query_postback_with_empty_body_returns_run_detail_response(self) -> None:
        service = RecordingCalloService()
        payload = load_fixture()

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({
                "ct_call_id": payload["ct_call_id"],
                "ct_transcribing": payload["ct_transcribing"],
            }),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.payloads, [payload])

    def test_query_decoding_preserves_transcription_and_ignores_extra_fields(
        self,
    ) -> None:
        service = RecordingCalloService()
        payload = load_fixture()
        transcription = payload["ct_transcribing"]
        assert isinstance(transcription, str)

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({
                "ct_call_id": "query-call",
                "ct_transcribing": transcription,
                "ct_phone": "+77000000000",
                "ct_campaign": "ignored-campaign",
            }),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            service.payloads,
            [{"ct_call_id": "query-call", "ct_transcribing": transcription}],
        )

    def test_duplicate_required_query_fields_return_safe_400(self) -> None:
        fixture = load_fixture()
        transcription = fixture["ct_transcribing"]
        assert isinstance(transcription, str)
        cases = (
            [
                ("ct_call_id", "first"),
                ("ct_call_id", "second"),
                ("ct_transcribing", transcription),
            ],
            [
                ("ct_call_id", "one"),
                ("ct_transcribing", transcription),
                ("ct_transcribing", transcription),
            ],
        )

        for params in cases:
            service = RecordingCalloService()
            with self.subTest(params=params):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    params=with_context(params),
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(service.payloads, [])

    def test_verified_mixed_postback_shape_is_accepted(self) -> None:
        service = RecordingCalloService()
        fixture = load_fixture()
        call_id = fixture["ct_call_id"]

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({"ct_call_id": call_id}),
            data={
                "ct_call_id": call_id,
                "ct_transcribing": fixture["ct_transcribing"],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.payloads, [fixture])

    def test_identical_call_id_in_query_and_form_is_accepted(self) -> None:
        service = RecordingCalloService()
        fixture = load_fixture()
        call_id = fixture["ct_call_id"]

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({
                "ct_call_id": call_id,
                "ct_transcribing": fixture["ct_transcribing"],
            }),
            data={"ct_call_id": call_id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.payloads, [fixture])

    def test_conflicting_call_id_between_query_and_form_returns_400(self) -> None:
        service = RecordingCalloService()
        fixture = load_fixture()

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({"ct_call_id": "query-call"}),
            data={
                "ct_call_id": "form-call",
                "ct_transcribing": fixture["ct_transcribing"],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(service.payloads, [])

    def test_identical_transcription_in_query_and_form_is_accepted(self) -> None:
        service = RecordingCalloService()
        fixture = load_fixture()
        transcription = fixture["ct_transcribing"]

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({
                "ct_call_id": fixture["ct_call_id"],
                "ct_transcribing": transcription,
            }),
            data={"ct_transcribing": transcription},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.payloads, [fixture])

    def test_conflicting_transcription_between_sources_returns_400(self) -> None:
        service = RecordingCalloService()
        fixture = load_fixture()

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            params=with_context({
                "ct_call_id": fixture["ct_call_id"],
                "ct_transcribing": fixture["ct_transcribing"],
            }),
            data={"ct_transcribing": "[]"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(service.payloads, [])

    def test_required_fields_can_be_split_between_query_and_form(self) -> None:
        fixture = load_fixture()
        cases = (
            (
                {"ct_call_id": fixture["ct_call_id"]},
                {"ct_transcribing": fixture["ct_transcribing"]},
            ),
            (
                {"ct_transcribing": fixture["ct_transcribing"]},
                {"ct_call_id": fixture["ct_call_id"]},
            ),
        )

        for params, data in cases:
            service = RecordingCalloService()
            with self.subTest(params=params, data=data):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    params=with_context(params),
                    data=data,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(service.payloads, [fixture])

    def test_query_missing_required_field_returns_safe_400(self) -> None:
        fixture = load_fixture()
        cases = (
            {"ct_call_id": fixture["ct_call_id"]},
            {"ct_transcribing": fixture["ct_transcribing"]},
        )

        for params in cases:
            service = RecordingCalloService()
            with self.subTest(params=params):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    params=with_context(params),
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(service.payloads, [])

    def test_valid_form_postback_returns_existing_run_detail_response(self) -> None:
        provider = PassProvider()
        payload = load_fixture()

        response = TestClient(
            create_app(callo_run_service=CalloRunService(provider=provider))
        ).post(CALLO_URL, data=payload)

        self.assertEqual(response.status_code, 200)
        rendered = response.json()
        self.assertEqual(rendered["id"], "run:external:callo:260825000000001")
        self.assertEqual(rendered["status"], "completed")
        self.assertEqual(rendered["summary"], {"total": 1, "passed": 1, "failed": 0})
        self.assertEqual(
            rendered["conversations"][0]["id"],
            "external:callo:260825000000001",
        )
        self.assertEqual(rendered["conversations"][0]["provider_calls"], provider.calls)

    def test_url_decoding_preserves_required_values_and_discards_extra_fields(self) -> None:
        service = RecordingCalloService()
        payload = load_fixture()
        call_id = "call+with/slash and space"
        transcription = payload["ct_transcribing"]
        assert isinstance(transcription, str)
        encoded = urlencode(
            {
                "ct_call_id": call_id,
                "ct_transcribing": transcription,
                "ct_phone": "+77000000000",
                "ct_recording_url": "https://private.invalid/recording-secret",
                "ct_campaign": "private-campaign",
            }
        )

        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            content=encoded,
            headers={"Content-Type": f"{FORM_CONTENT_TYPE}; charset=utf-8"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            service.payloads,
            [{"ct_call_id": call_id, "ct_transcribing": transcription}],
        )
        rendered = response.text
        self.assertNotIn("+77000000000", rendered)
        self.assertNotIn("recording-secret", rendered)
        self.assertNotIn("private-campaign", rendered)

    def test_missing_required_fields_return_safe_400_without_evaluation(self) -> None:
        fixture = load_fixture()
        for missing_field in ("ct_call_id", "ct_transcribing"):
            service = RecordingCalloService()
            payload = dict(fixture)
            payload.pop(missing_field)
            with self.subTest(missing_field=missing_field):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    data=payload,
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(service.payloads, [])

    def test_duplicate_required_fields_return_safe_400(self) -> None:
        fixture = load_fixture()
        transcription = fixture["ct_transcribing"]
        assert isinstance(transcription, str)
        cases = (
            [
                ("ct_call_id", "first"),
                ("ct_call_id", "second"),
                ("ct_transcribing", transcription),
            ],
            [
                ("ct_call_id", "one"),
                ("ct_transcribing", transcription),
                ("ct_transcribing", transcription),
            ],
        )
        for fields in cases:
            service = RecordingCalloService()
            with self.subTest(fields=fields):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    content=urlencode(fields),
                    headers={"Content-Type": FORM_CONTENT_TYPE},
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(service.payloads, [])

    def test_invalid_transcription_returns_safe_400_without_echoing_body(self) -> None:
        private_transcript = "private transcript body marker"
        response = TestClient(
            create_app(callo_run_service=CalloRunService(provider=PassProvider()))
        ).post(
            CALLO_URL,
            data={
                "ct_call_id": "call-private",
                "ct_transcribing": private_transcript,
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": "The Callo postback is invalid or unsupported."},
        )
        self.assertNotIn(private_transcript, response.text)
        self.assertNotIn("call-private", response.text)

    def test_unsupported_content_types_return_415(self) -> None:
        for content_type in ("application/json", "multipart/form-data", "text/plain"):
            service = RecordingCalloService()
            with self.subTest(content_type=content_type):
                response = TestClient(create_app(callo_run_service=service)).post(
                    CALLO_URL,
                    content="{}",
                    headers={"Content-Type": content_type},
                )
                self.assertEqual(response.status_code, 415)
                self.assertEqual(service.payloads, [])

    def test_oversized_content_length_is_rejected_before_evaluation(self) -> None:
        service = RecordingCalloService()
        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            content="ct_call_id=small",
            headers={
                "Content-Type": FORM_CONTENT_TYPE,
                "Content-Length": str(CALLO_POSTBACK_MAX_BYTES + 1),
            },
        )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(service.payloads, [])

    def test_oversized_stream_is_rejected_when_content_length_is_incorrect(self) -> None:
        service = RecordingCalloService()
        response = TestClient(create_app(callo_run_service=service)).post(
            CALLO_URL,
            content=b"x" * (CALLO_POSTBACK_MAX_BYTES + 1),
            headers={
                "Content-Type": FORM_CONTENT_TYPE,
                "Content-Length": "1",
            },
        )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(service.payloads, [])

    def test_provider_failure_returns_safe_500(self) -> None:
        response = TestClient(
            create_app(
                callo_run_service=CalloRunService(provider=FailingProvider())
            ),
            raise_server_exceptions=False,
        ).post(CALLO_URL, data=load_fixture())

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "The Callo postback could not be evaluated."},
        )
        self.assertNotIn("private provider failure", response.text)


if __name__ == "__main__":
    unittest.main()
