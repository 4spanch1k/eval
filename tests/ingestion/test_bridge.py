from __future__ import annotations

import unittest

from eval_core.domain import ConversationStatus, MessageSpeaker
from eval_ingestion.bridge import to_eval_conversation
from eval_ingestion.models import (
    ExternalConversation,
    ExternalProvider,
    ExternalSpeaker,
    ExternalTurn,
)


class IngestionBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.external = ExternalConversation(
            provider=ExternalProvider.VAPI,
            external_id="call-123",
            provider_agent_id="provider-agent-9",
            turns=(
                ExternalTurn(index=0, speaker=ExternalSpeaker.USER, text="Hello"),
                ExternalTurn(index=1, speaker=ExternalSpeaker.AGENT, text="Hi"),
            ),
        )

    def test_bridge_uses_caller_context_and_deterministic_ids(self) -> None:
        conversation = to_eval_conversation(
            self.external,
            scenario_id="scenario-owned-by-caller",
            internal_agent_id="internal-agent-1",
        )

        self.assertEqual(conversation.id, "external:vapi:call-123")
        self.assertEqual(conversation.scenario_id, "scenario-owned-by-caller")
        self.assertEqual(conversation.agent_id, "internal-agent-1")
        self.assertNotEqual(conversation.agent_id, self.external.provider_agent_id)
        self.assertEqual(conversation.status, ConversationStatus.COMPLETED)
        self.assertEqual(
            tuple(message.id for message in conversation.messages),
            (
                "external:vapi:call-123:message:0",
                "external:vapi:call-123:message:1",
            ),
        )
        self.assertEqual(
            tuple(message.turn_index for message in conversation.messages),
            (0, 1),
        )
        self.assertEqual(
            tuple(message.speaker for message in conversation.messages),
            (MessageSpeaker.USER, MessageSpeaker.AGENT),
        )
        self.assertEqual(
            tuple(message.content for message in conversation.messages),
            ("Hello", "Hi"),
        )

    def test_bridge_is_deterministic(self) -> None:
        first = to_eval_conversation(
            self.external,
            scenario_id="scenario-1",
            internal_agent_id="agent-1",
        )
        second = to_eval_conversation(
            self.external,
            scenario_id="scenario-1",
            internal_agent_id="agent-1",
        )
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
