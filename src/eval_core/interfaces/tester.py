from typing import Protocol, runtime_checkable

from eval_core.domain.models import Conversation, Message, Scenario


@runtime_checkable
class SyntheticTester(Protocol):
    """Produces one user turn from scenario instructions and transcript state."""

    def next_message(self, *, scenario: Scenario, conversation: Conversation) -> Message:
        """Return the next synthetic-user message for the supplied scenario."""
