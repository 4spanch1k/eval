from typing import Protocol, runtime_checkable

from eval_core.domain.models import Agent, Conversation, Message


@runtime_checkable
class AgentAdapter(Protocol):
    """Produces one agent turn without exposing a provider-specific implementation."""

    def respond(self, *, agent: Agent, conversation: Conversation) -> Message:
        """Return the next agent message for the supplied conversation."""
