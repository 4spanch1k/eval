import unittest

from eval_core.demo import DeterministicDummyAgentAdapter, DeterministicSyntheticTester, demo_agent, demo_scenario
from eval_core.domain import (
    AgentImplementationConfig,
    Conversation,
    ConversationEndReason,
    ConversationStatus,
    GeneratedTurn,
    Message,
    MessageSpeaker,
    Scenario,
    TesterContext,
)
from eval_core.runner import ConversationRunner


class EndlessTester:
    def next_message(self, *, context: TesterContext, conversation: Conversation) -> GeneratedTurn:
        return GeneratedTurn(speaker=MessageSpeaker.USER, content="Continue")


class EndlessAgent:
    def respond(self, *, agent: AgentImplementationConfig, conversation: Conversation) -> GeneratedTurn:
        return GeneratedTurn(speaker=MessageSpeaker.AGENT, content="Continue")


class EarlyEndingTester:
    def next_message(self, *, context: TesterContext, conversation: Conversation) -> GeneratedTurn:
        return GeneratedTurn(speaker=MessageSpeaker.USER, content="Goodbye", end_conversation=True)


class InvalidAgentSpeaker:
    def respond(self, *, agent: AgentImplementationConfig, conversation: Conversation) -> GeneratedTurn:
        return GeneratedTurn(speaker=MessageSpeaker.USER, content="This should be an agent message")


class ConversationRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = demo_scenario()
        self.agent = demo_agent()

    def test_runner_preserves_tester_then_agent_order_and_full_transcript(self) -> None:
        result = ConversationRunner(
            tester=DeterministicSyntheticTester(),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=self.scenario, agent=self.agent)

        self.assertEqual(
            tuple(message.speaker for message in result.transcript),
            (
                MessageSpeaker.USER,
                MessageSpeaker.AGENT,
                MessageSpeaker.USER,
                MessageSpeaker.AGENT,
                MessageSpeaker.USER,
                MessageSpeaker.AGENT,
            ),
        )
        self.assertEqual(tuple(message.turn_index for message in result.transcript), tuple(range(6)))
        self.assertEqual(result.reason, ConversationEndReason.AGENT_ENDED)
        self.assertEqual(result.turns, 3)
        self.assertEqual(result.conversation.status, ConversationStatus.COMPLETED)

    def test_max_turns_limits_full_tester_agent_cycles(self) -> None:
        scenario = Scenario(
            id=self.scenario.id,
            name=self.scenario.name,
            description=self.scenario.description,
            tester_context=self.scenario.tester_context,
            expectation=self.scenario.expectation,
            max_turns=2,
        )

        result = ConversationRunner(tester=EndlessTester(), agent_adapter=EndlessAgent()).run(
            scenario=scenario,
            agent=self.agent,
        )

        self.assertEqual(result.reason, ConversationEndReason.MAX_TURNS_REACHED)
        self.assertEqual(result.turns, 2)
        self.assertEqual(len(result.transcript), 4)
        self.assertEqual(result.conversation.status, ConversationStatus.COMPLETED)

    def test_tester_can_end_conversation_before_agent_reply(self) -> None:
        result = ConversationRunner(tester=EarlyEndingTester(), agent_adapter=EndlessAgent()).run(
            scenario=self.scenario,
            agent=self.agent,
        )

        self.assertEqual(result.reason, ConversationEndReason.TESTER_ENDED)
        self.assertEqual(result.turns, 0)
        self.assertEqual(len(result.transcript), 1)
        self.assertEqual(result.conversation.status, ConversationStatus.COMPLETED)

    def test_runner_returns_error_for_invalid_participant_speaker(self) -> None:
        result = ConversationRunner(tester=EndlessTester(), agent_adapter=InvalidAgentSpeaker()).run(
            scenario=self.scenario,
            agent=self.agent,
        )

        self.assertEqual(result.reason, ConversationEndReason.ERROR)
        self.assertEqual(result.conversation.status, ConversationStatus.FAILED)
        self.assertIn("agent must produce agent messages", result.error or "")

    def test_domain_rejects_invalid_speaker_and_finished_conversation_append(self) -> None:
        with self.assertRaisesRegex(TypeError, "speaker"):
            Message(id="invalid", speaker="not-a-speaker", content="Invalid", turn_index=0)  # type: ignore[arg-type]

        completed = Conversation(id="conv-1", scenario_id=self.scenario.id, agent_id=self.agent.id).start().finish(
            ConversationStatus.COMPLETED
        )
        message = Message(id="msg-1", speaker=MessageSpeaker.USER, content="Late", turn_index=0)
        with self.assertRaisesRegex(ValueError, "running"):
            completed.append(message)


if __name__ == "__main__":
    unittest.main()
