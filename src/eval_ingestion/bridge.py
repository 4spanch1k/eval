"""Pure conversion from provider-neutral ingestion data into eval_core."""

from eval_core.domain import Conversation, ConversationStatus, Message, MessageSpeaker
from eval_ingestion.models import ExternalConversation, ExternalSpeaker


_SPEAKER_MAP = {
    ExternalSpeaker.USER: MessageSpeaker.USER,
    ExternalSpeaker.AGENT: MessageSpeaker.AGENT,
}


def to_eval_conversation(
    external: ExternalConversation,
    *,
    scenario_id: str,
    internal_agent_id: str,
) -> Conversation:
    """Build a completed eval conversation using caller-owned evaluation context."""

    conversation_id = f"external:{external.provider.value}:{external.external_id}"
    messages = tuple(
        Message(
            id=f"{conversation_id}:message:{turn.index}",
            speaker=_SPEAKER_MAP[turn.speaker],
            content=turn.text,
            turn_index=turn.index,
        )
        for turn in external.turns
    )
    return Conversation(
        id=conversation_id,
        scenario_id=scenario_id,
        agent_id=internal_agent_id,
        messages=messages,
        status=ConversationStatus.COMPLETED,
    )
