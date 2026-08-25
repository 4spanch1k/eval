from __future__ import annotations

import copy
import json
import math
import unittest
from dataclasses import fields
from pathlib import Path

from eval_core.domain import ConversationStatus, MessageSpeaker
from eval_ingestion import to_eval_conversation
from eval_ingestion.errors import (
    EmptyTranscriptError,
    InvalidProviderPayloadError,
    MalformedTurnError,
    MissingExternalIdError,
    MissingTranscriptError,
    UnknownSpeakerRoleError,
)
from eval_ingestion.interfaces import ConversationIngestionAdapter
from eval_ingestion.models import ExternalConversation, ExternalProvider, ExternalSpeaker
from eval_ingestion.providers import CalloConversationAdapter


FIXTURE = Path(__file__).parent / "fixtures" / "callo_success_postback.json"


def load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def transcription(payload: dict[str, object]) -> list[dict[str, object]]:
    value = payload["ct_transcribing"]
    assert isinstance(value, str)
    decoded = json.loads(value)
    assert isinstance(decoded, list)
    return decoded


def replace_transcription(
    payload: dict[str, object],
    turns: list[object],
) -> dict[str, object]:
    updated = copy.deepcopy(payload)
    updated["ct_transcribing"] = json.dumps(turns, ensure_ascii=False)
    return updated


class CalloConversationAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = CalloConversationAdapter()

    def test_adapter_satisfies_provider_neutral_protocol(self) -> None:
        self.assertIsInstance(self.adapter, ConversationIngestionAdapter)

    def test_valid_postback_normalizes_verified_shape(self) -> None:
        result = self.adapter.normalize(load_fixture())

        self.assertEqual(result.provider, ExternalProvider.CALLO)
        self.assertEqual(result.external_id, "260825000000001")
        self.assertIsNone(result.provider_agent_id)
        self.assertIsNone(result.started_at)
        self.assertIsNone(result.ended_at)
        self.assertIsNone(result.end_reason)
        self.assertEqual(
            tuple(turn.speaker for turn in result.turns),
            (
                ExternalSpeaker.AGENT,
                ExternalSpeaker.USER,
                ExternalSpeaker.AGENT,
                ExternalSpeaker.USER,
            ),
        )
        self.assertEqual(tuple(turn.index for turn in result.turns), (0, 1, 2, 3))

    def test_provider_order_and_exact_asr_text_are_preserved(self) -> None:
        payload = load_fixture()
        turns = transcription(payload)
        turns[1]["normal_text"] = "  Я хачу узнать где мой заказ  "

        result = self.adapter.normalize(replace_transcription(payload, turns))

        self.assertEqual(result.turns[1].text, "  Я хачу узнать где мой заказ  ")
        self.assertEqual(result.turns[2].text, "Назовите номер заказа.")

    def test_turn_and_conversation_timing_are_transcript_backed(self) -> None:
        result = self.adapter.normalize(load_fixture())

        self.assertEqual(result.turns[0].start_offset_seconds, 2.12)
        self.assertAlmostEqual(result.turns[0].duration_seconds or 0, 7.6)
        self.assertEqual(result.turns[3].start_offset_seconds, 18.0)
        self.assertEqual(result.turns[3].duration_seconds, 3.25)
        self.assertEqual(result.duration_seconds, 21.25)

    def test_missing_and_empty_call_id_are_rejected(self) -> None:
        missing = load_fixture()
        missing.pop("ct_call_id")
        with self.assertRaises(MissingExternalIdError):
            self.adapter.normalize(missing)

        empty = load_fixture()
        empty["ct_call_id"] = "  "
        with self.assertRaises(MissingExternalIdError):
            self.adapter.normalize(empty)

    def test_missing_non_string_invalid_and_non_list_transcription_are_rejected(self) -> None:
        missing = load_fixture()
        missing.pop("ct_transcribing")
        with self.assertRaises(MissingTranscriptError):
            self.adapter.normalize(missing)

        for value in ([], "not-json", "{}"):
            payload = load_fixture()
            payload["ct_transcribing"] = value
            with self.subTest(value=value):
                with self.assertRaises(InvalidProviderPayloadError):
                    self.adapter.normalize(payload)

    def test_empty_transcription_is_rejected(self) -> None:
        payload = load_fixture()
        payload["ct_transcribing"] = "[]"
        with self.assertRaises(EmptyTranscriptError):
            self.adapter.normalize(payload)

    def test_malformed_items_and_missing_channel_are_rejected(self) -> None:
        payload = load_fixture()
        with self.assertRaises(MalformedTurnError):
            self.adapter.normalize(replace_transcription(payload, ["not-an-object"]))

        turns = transcription(payload)
        turns[0].pop("channel")
        with self.assertRaises(MalformedTurnError):
            self.adapter.normalize(replace_transcription(payload, turns))

    def test_unknown_channel_is_rejected_without_echoing_transcript(self) -> None:
        payload = load_fixture()
        turns = transcription(payload)
        turns[0]["channel"] = 2
        turns[0]["normal_text"] = "private transcript marker"

        with self.assertRaises(UnknownSpeakerRoleError) as context:
            self.adapter.normalize(replace_transcription(payload, turns))
        self.assertNotIn("private transcript marker", str(context.exception))

    def test_missing_or_empty_normal_text_is_rejected(self) -> None:
        payload = load_fixture()
        for invalid in (None, "  "):
            turns = transcription(payload)
            if invalid is None:
                turns[0].pop("normal_text")
            else:
                turns[0]["normal_text"] = invalid
            with self.subTest(invalid=invalid):
                with self.assertRaises(MalformedTurnError):
                    self.adapter.normalize(replace_transcription(payload, turns))

    def test_invalid_non_finite_negative_and_reversed_timing_are_rejected(self) -> None:
        payload = load_fixture()
        cases = (
            ("start_time", "invalid"),
            ("start_time", -1),
            ("start_time", math.inf),
            ("end_time", math.nan),
            ("end_time", 1.0),
        )
        for field_name, value in cases:
            turns = transcription(payload)
            turns[0][field_name] = value
            with self.subTest(field_name=field_name, value=value):
                with self.assertRaises(MalformedTurnError):
                    self.adapter.normalize(replace_transcription(payload, turns))

    def test_arbitrary_postback_fields_are_ignored(self) -> None:
        payload = load_fixture()
        payload.update(
            {
                "phone_number": "+70000000000",
                "recording_url": "https://example.invalid/private.mp3",
                "cost": 99,
                "expected_verdict": "FAIL",
            }
        )

        result = self.adapter.normalize(payload)

        self.assertEqual(result.external_id, "260825000000001")
        normalized_fields = {field.name for field in fields(ExternalConversation)}
        self.assertTrue(
            normalized_fields.isdisjoint(
                {"raw_payload", "phone_number", "recording_url", "cost", "expected_verdict"}
            )
        )

    def test_existing_bridge_preserves_caller_context_and_deterministic_ids(self) -> None:
        external = self.adapter.normalize(load_fixture())

        first = to_eval_conversation(
            external,
            scenario_id="caller-owned-scenario",
            internal_agent_id="caller-owned-agent",
        )
        second = to_eval_conversation(
            external,
            scenario_id="caller-owned-scenario",
            internal_agent_id="caller-owned-agent",
        )

        self.assertEqual(first, second)
        self.assertEqual(first.id, "external:callo:260825000000001")
        self.assertEqual(first.scenario_id, "caller-owned-scenario")
        self.assertEqual(first.agent_id, "caller-owned-agent")
        self.assertEqual(first.status, ConversationStatus.COMPLETED)
        self.assertEqual(
            tuple(message.speaker for message in first.messages),
            (
                MessageSpeaker.AGENT,
                MessageSpeaker.USER,
                MessageSpeaker.AGENT,
                MessageSpeaker.USER,
            ),
        )
        self.assertEqual(
            tuple(message.id for message in first.messages),
            tuple(f"external:callo:260825000000001:message:{index}" for index in range(4)),
        )


if __name__ == "__main__":
    unittest.main()
