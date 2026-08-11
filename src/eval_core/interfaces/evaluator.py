from typing import Protocol, runtime_checkable

from eval_core.domain.models import AgentSpecification, Conversation, EvaluationResult, Scenario


@runtime_checkable
class Evaluator(Protocol):
    """Future port for evaluating a transcript against scenario and canonical specification."""

    def evaluate(
        self,
        *,
        scenario: Scenario,
        specification: AgentSpecification,
        conversation: Conversation,
    ) -> EvaluationResult:
        """Return a machine-readable evaluation without mutating the conversation."""
