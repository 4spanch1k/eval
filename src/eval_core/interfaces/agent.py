from typing import Protocol, runtime_checkable

from eval_core.domain.models import Agent, Conversation, GeneratedTurn


@runtime_checkable
class AgentAdapter(Protocol):
    """Produces one agent turn without exposing a provider-specific implementation."""

    def respond(self, *, agent: Agent, conversation: Conversation) -> GeneratedTurn:
        """Return the next agent turn; the runner assigns its message identity and index."""
