from __future__ import annotations

import copy
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from eval_ingestion.errors import (
    EmptyTranscriptError,
    IncompleteExternalConversationError,
    InvalidProviderPayloadError,
    MalformedTurnError,
    MissingExternalIdError,
    MissingTranscriptError,
    UnknownSpeakerRoleError,
)
from eval_ingestion.interfaces import ConversationIngestionAdapter
from eval_ingestion.models import ExternalProvider, ExternalSpeaker
from eval_ingestion.providers import VapiConversationAdapter


FIXTURE = Path(__file__).parent / "fixtures" / "vapi_completed_call.json"


def load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class VapiConversationAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = VapiConversationAdapter()

    def test_adapter_satisfies_provider_neutral_protocol(self) -> None:
        self.assertIsInstance(self.adapter, ConversationIngestionAdapter)

    def test_valid_completed_call_normalizes_verified_shape(self) -> None:
        result = self.adapter.normalize(load_fixture())

        self.assertEqual(result.provider, ExternalProvider.VAPI)
        self.assertEqual(result.external_id, "vapi-call-sanitized-001")
        self.assertEqual(result.provider_agent_id, "vapi-assistant-demo")
        self.assertEqual(
            tuple(turn.speaker for turn in result.turns),
            (
                ExternalSpeaker.USER,
                ExternalSpeaker.AGENT,
                ExternalSpeaker.USER,
                ExternalSpeaker.AGENT,
                ExternalSpeaker.USER,
                ExternalSpeaker.AGENT,
            ),
        )
        self.assertEqual(tuple(turn.index for turn in result.turns), tuple(range(6)))
        self.assertEqual(result.turns[0].text, "Where is my order?")
        self.assertEqual(result.turns[1].text, "Please provide your order number.")
        self.assertEqual(result.turns[3].text, "I cannot check a specific order without its number.")

    def test_system_turn_is_excluded_without_breaking_order_or_indices(self) -> None:
        result = self.adapter.normalize(load_fixture())
        self.assertNotIn(
            "Sanitized technical instruction",
            tuple(turn.text for turn in result.turns),
        )
        self.assertEqual(result.turns[-1].text, "I will transfer the conversation.")
        self.assertEqual(tuple(turn.index for turn in result.turns), tuple(range(6)))

    def test_timestamps_and_durations_normalize_to_utc_seconds(self) -> None:
        result = self.adapter.normalize(load_fixture())
        self.assertEqual(
            result.started_at,
            datetime(2026, 8, 25, 10, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            result.ended_at,
            datetime(2026, 8, 25, 10, 0, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(result.duration_seconds, 30.0)
        self.assertEqual(result.turns[0].start_offset_seconds, 1.5)
        self.assertEqual(result.turns[0].duration_seconds, 0.9)

    def test_created_at_is_used_only_when_started_at_is_absent(self) -> None:
        payload = load_fixture()
        payload.pop("startedAt")
        result = self.adapter.normalize(payload)
        self.assertEqual(
            result.started_at,
            datetime(2026, 8, 25, 9, 59, 55, tzinfo=timezone.utc),
        )
        self.assertEqual(result.duration_seconds, 35.0)

    def test_empty_and_missing_transcript_are_rejected(self) -> None:
        missing = load_fixture()
        missing.pop("messages")
        with self.assertRaises(MissingTranscriptError):
            self.adapter.normalize(missing)

        empty = load_fixture()
        empty["messages"] = []
        with self.assertRaises(EmptyTranscriptError):
            self.adapter.normalize(empty)

        technical_only = load_fixture()
        technical_only["messages"] = [{"role": "system", "message": "Technical"}]
        with self.assertRaises(EmptyTranscriptError):
            self.adapter.normalize(technical_only)

    def test_missing_call_id_is_rejected(self) -> None:
        payload = load_fixture()
        payload.pop("id")
        with self.assertRaises(MissingExternalIdError):
            self.adapter.normalize(payload)

    def test_malformed_turn_and_content_only_variant_are_rejected(self) -> None:
        malformed = load_fixture()
        malformed["messages"] = ["not-an-object"]
        with self.assertRaises(MalformedTurnError):
            self.adapter.normalize(malformed)

        unsupported_variant = load_fixture()
        unsupported_variant["messages"] = [
            {"role": "user", "content": "Not the verified Vapi field"}
        ]
        with self.assertRaises(MalformedTurnError):
            self.adapter.normalize(unsupported_variant)

    def test_unknown_conversational_role_is_rejected_without_echoing_payload(self) -> None:
        payload = load_fixture()
        secret_marker = "private-role-value"
        payload["messages"] = [{"role": secret_marker, "message": "sensitive text"}]
        with self.assertRaises(UnknownSpeakerRoleError) as context:
            self.adapter.normalize(payload)
        self.assertNotIn(secret_marker, str(context.exception))
        self.assertNotIn("sensitive text", str(context.exception))

    def test_invalid_timing_and_timestamp_are_rejected(self) -> None:
        invalid_duration = load_fixture()
        messages = copy.deepcopy(invalid_duration["messages"])
        assert isinstance(messages, list)
        assert isinstance(messages[1], dict)
        messages[1]["duration"] = -1
        invalid_duration["messages"] = messages
        with self.assertRaises(MalformedTurnError):
            self.adapter.normalize(invalid_duration)

        invalid_timestamp = load_fixture()
        invalid_timestamp["startedAt"] = "not-a-timestamp"
        with self.assertRaises(InvalidProviderPayloadError):
            self.adapter.normalize(invalid_timestamp)

    def test_non_completed_call_is_rejected(self) -> None:
        payload = load_fixture()
        payload["status"] = "in-progress"
        with self.assertRaises(IncompleteExternalConversationError):
            self.adapter.normalize(payload)


if __name__ == "__main__":
    unittest.main()
