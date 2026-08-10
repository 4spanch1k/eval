from typing import Protocol, runtime_checkable

from eval_core.domain.models import Conversation, GeneratedTurn, TesterContext


@runtime_checkable
class SyntheticTester(Protocol):
    """Produces one user turn from scenario instructions and transcript state."""

    def next_message(self, *, context: TesterContext, conversation: Conversation) -> GeneratedTurn:
        """Return the next synthetic-user turn; the runner assigns its message identity and index."""
