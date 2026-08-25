"""Provider-neutral ingestion boundary for completed external conversations."""

from eval_ingestion.bridge import to_eval_conversation
from eval_ingestion.interfaces import ConversationIngestionAdapter
from eval_ingestion.models import (
    ExternalConversation,
    ExternalProvider,
    ExternalSpeaker,
    ExternalTurn,
)

__all__ = [
    "ConversationIngestionAdapter",
    "ExternalConversation",
    "ExternalProvider",
    "ExternalSpeaker",
    "ExternalTurn",
    "to_eval_conversation",
]
