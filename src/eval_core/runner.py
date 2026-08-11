"""In-memory orchestration for one deterministic text conversation."""

from __future__ import annotations

from dataclasses import dataclass

from eval_core.domain import (
    AgentImplementationConfig,
    Conversation,
    ConversationEndReason,
    ConversationResult,
    ConversationStatus,
    GeneratedTurn,
    Message,
    MessageSpeaker,
    Scenario,
)
from eval_core.interfaces import AgentAdapter, SyntheticTester


@dataclass(frozen=True, slots=True)
class ConversationRunner:
    """Runs bounded tester-to-agent turns and retains the entire transcript in memory."""

    tester: SyntheticTester
    agent_adapter: AgentAdapter

    def run(
        self,
        *,
        scenario: Scenario,
        agent: AgentImplementationConfig,
        conversation_id: str | None = None,
    ) -> ConversationResult:
        conversation = Conversation(
            id=conversation_id or f"conversation:{scenario.id}",
            scenario_id=scenario.id,
            agent_id=agent.id,
        ).start()
        completed_turns = 0

        try:
            for _ in range(scenario.max_turns):
                tester_turn = self.tester.next_message(context=scenario.tester_context, conversation=conversation)
                self._ensure_speaker(tester_turn, MessageSpeaker.USER, "tester")
                conversation = self._append(conversation, tester_turn)
                if tester_turn.end_conversation:
                    return self._result(conversation, ConversationEndReason.TESTER_ENDED, completed_turns)

                agent_turn = self.agent_adapter.respond(agent=agent, conversation=conversation)
                self._ensure_speaker(agent_turn, MessageSpeaker.AGENT, "agent")
                conversation = self._append(conversation, agent_turn)
                completed_turns += 1
                if agent_turn.end_conversation:
                    return self._result(conversation, ConversationEndReason.AGENT_ENDED, completed_turns)

            return self._result(conversation, ConversationEndReason.MAX_TURNS_REACHED, completed_turns)
        except Exception as error:
            failed = conversation.finish(ConversationStatus.FAILED)
            return ConversationResult(
                conversation=failed,
                reason=ConversationEndReason.ERROR,
                turns=completed_turns,
                error=str(error),
            )

    @staticmethod
    def _append(conversation: Conversation, turn: GeneratedTurn) -> Conversation:
        message = Message(
            id=f"{conversation.id}:{len(conversation.messages)}",
            speaker=turn.speaker,
            content=turn.content,
            turn_index=len(conversation.messages),
        )
        return conversation.append(message)

    @staticmethod
    def _ensure_speaker(turn: GeneratedTurn, expected: MessageSpeaker, participant: str) -> None:
        if turn.speaker is not expected:
            raise ValueError(f"{participant} must produce {expected.value} messages")

    @staticmethod
    def _result(
        conversation: Conversation,
        reason: ConversationEndReason,
        turns: int,
    ) -> ConversationResult:
        return ConversationResult(
            conversation=conversation.finish(ConversationStatus.COMPLETED),
            reason=reason,
            turns=turns,
        )
