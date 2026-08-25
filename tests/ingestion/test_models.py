from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError, fields

from eval_ingestion.models import (
    ExternalConversation,
    ExternalProvider,
    ExternalSpeaker,
    ExternalTurn,
)


class ExternalModelTests(unittest.TestCase):
    def test_models_are_immutable(self) -> None:
        turn = ExternalTurn(index=0, speaker=ExternalSpeaker.USER, text="Hello")
        with self.assertRaises(FrozenInstanceError):
            turn.text = "Changed"  # type: ignore[misc]

    def test_conversation_requires_contiguous_indices(self) -> None:
        with self.assertRaisesRegex(ValueError, "contiguous"):
            ExternalConversation(
                provider=ExternalProvider.VAPI,
                external_id="call-1",
                turns=(ExternalTurn(index=1, speaker=ExternalSpeaker.USER, text="Hello"),),
            )

    def test_ingestion_dto_contains_no_oracle_or_raw_payload_fields(self) -> None:
        field_names = {field.name for field in fields(ExternalConversation)}
        forbidden = {
            "raw_payload",
            "scenario",
            "expectation",
            "known_bug",
            "expected_verdict",
            "expected_category",
            "agent_specification",
        }
        self.assertTrue(field_names.isdisjoint(forbidden))


if __name__ == "__main__":
    unittest.main()
