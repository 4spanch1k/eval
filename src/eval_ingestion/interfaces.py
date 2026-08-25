"""Provider adapter ports for external conversation normalization."""

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from eval_ingestion.models import ExternalConversation


@runtime_checkable
class ConversationIngestionAdapter(Protocol):
    def normalize(self, payload: Mapping[str, object]) -> ExternalConversation:
        """Normalize one already-loaded completed provider conversation."""
