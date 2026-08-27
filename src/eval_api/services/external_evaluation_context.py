"""Application-owned evaluation contexts for external conversations."""

from __future__ import annotations

from dataclasses import dataclass

from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import (
    AgentSpecification,
    Scenario,
    ScenarioExpectation,
    ScenarioPersona,
    TesterContext,
)


DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID = "demo-order-status-missing-number"
DEMO_CANONICAL_ONLY_CONTEXT_ID = "demo-canonical-only"
DEMO_INTERNAL_AGENT_ID = "demo-store-agent"


def _required_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must not be empty")
    return normalized


@dataclass(frozen=True, slots=True)
class ExternalEvaluationContext:
    """Explicit application context selected before external evaluation."""

    id: str
    title: str
    description: str
    scenario: Scenario
    specification: AgentSpecification
    internal_agent_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _required_text(self.id, "id"))
        object.__setattr__(self, "title", _required_text(self.title, "title"))
        object.__setattr__(
            self,
            "description",
            _required_text(self.description, "description"),
        )
        object.__setattr__(
            self,
            "internal_agent_id",
            _required_text(self.internal_agent_id, "internal_agent_id"),
        )
        if not isinstance(self.scenario, Scenario):
            raise TypeError("scenario must be a Scenario")
        if not isinstance(self.specification, AgentSpecification):
            raise TypeError("specification must be an AgentSpecification")


class ExternalEvaluationContextError(ValueError):
    """Base class for safe external-context resolution failures."""


class MissingExternalEvaluationContextError(ExternalEvaluationContextError):
    """The caller did not select an evaluation context."""


class UnknownExternalEvaluationContextError(ExternalEvaluationContextError):
    """The caller selected an unknown evaluation context."""


def _canonical_only_scenario() -> Scenario:
    return Scenario(
        id="external_canonical_only",
        name="Canonical rules only",
        description=(
            "Evaluate an external conversation against the canonical agent specification "
            "without scenario-specific expectations."
        ),
        tester_context=TesterContext(
            persona=ScenarioPersona(
                role="external_customer",
                language="unspecified",
                tone="unspecified",
            ),
            goal="Provide an already completed external conversation for evaluation.",
        ),
        expectation=ScenarioExpectation(),
        tags=("external", "canonical_only"),
    )


_EXTERNAL_EVALUATION_CONTEXTS = (
    ExternalEvaluationContext(
        id=DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
        title="Order status without a number",
        description=(
            "Apply the demo order-status scenario for a customer who cannot provide "
            "the required order number."
        ),
        scenario=demo_scenario_by_id("status_without_order_number"),
        specification=demo_agent_specification(),
        internal_agent_id=DEMO_INTERNAL_AGENT_ID,
    ),
    ExternalEvaluationContext(
        id=DEMO_CANONICAL_ONLY_CONTEXT_ID,
        title="Canonical rules only",
        description=(
            "Evaluate only the demo agent's canonical behavioral rules, without "
            "scenario-specific required or forbidden behaviors."
        ),
        scenario=_canonical_only_scenario(),
        specification=demo_agent_specification(),
        internal_agent_id=DEMO_INTERNAL_AGENT_ID,
    ),
)
_EXTERNAL_EVALUATION_CONTEXT_BY_ID = {
    context.id: context for context in _EXTERNAL_EVALUATION_CONTEXTS
}


def external_evaluation_contexts() -> tuple[ExternalEvaluationContext, ...]:
    """Return the immutable caller-visible context catalog in stable order."""

    return _EXTERNAL_EVALUATION_CONTEXTS


def resolve_external_evaluation_context(
    context_id: str | None,
) -> ExternalEvaluationContext:
    """Resolve one explicitly selected context without transcript inference."""

    if context_id is None or not context_id.strip():
        raise MissingExternalEvaluationContextError(
            "An evaluation context is required."
        )
    try:
        return _EXTERNAL_EVALUATION_CONTEXT_BY_ID[context_id.strip()]
    except KeyError:
        raise UnknownExternalEvaluationContextError(
            "Unknown evaluation context."
        ) from None
