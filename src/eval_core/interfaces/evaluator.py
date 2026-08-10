from typing import Protocol, runtime_checkable

from eval_core.domain.models import Agent, Conversation, Evaluation, Scenario


@runtime_checkable
class Evaluator(Protocol):
    """Evaluates a completed conversation against its scenario and agent metadata."""

    def evaluate(
        self,
        *,
        scenario: Scenario,
        agent: Agent,
        conversation: Conversation,
    ) -> Evaluation:
        """Return a machine-readable evaluation without mutating the conversation."""
