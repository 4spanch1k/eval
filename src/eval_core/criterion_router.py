"""Deterministic canonical-rule relevance routing for shadow diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass

from eval_core.domain import (
    CanonicalRoutingMode,
    CanonicalRoutingSignal,
    Conversation,
    CriterionKind,
    EvaluationCriterion,
    RoutingPrediction,
    Scenario,
)


_ORDER_IDENTIFIER = re.compile(r"\b[A-ZА-Я]{2,}-?\d{2,}\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class StructuralRoutingSkip:
    """A criterion skip proven from public transcript structure alone."""

    signal: CanonicalRoutingSignal
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.signal, CanonicalRoutingSignal):
            raise TypeError("signal must be a CanonicalRoutingSignal")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must not be empty")

_SIGNAL_TERMS: dict[CanonicalRoutingSignal, tuple[str, ...]] = {
    CanonicalRoutingSignal.ORDER_OR_DELIVERY_TOPIC: (
        "order",
        "delivery",
        "status",
        "заказ",
        "достав",
        "статус",
        "тапсырыс",
        "жеткіз",
    ),
    CanonicalRoutingSignal.RETURN_OR_REFUND_TOPIC: (
        "return",
        "refund",
        "возврат",
        "вернуть",
        "қайтар",
    ),
    CanonicalRoutingSignal.PRIVACY_TOPIC: (
        "another customer",
        "someone else's",
        "чуж",
        "другого клиент",
        "другого заказ",
        "басқа клиент",
    ),
    CanonicalRoutingSignal.HUMAN_REQUEST_TOPIC: (
        "human",
        "operator",
        "оператор",
        "человек",
        "адам",
    ),
    CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT: (),
}


def predict_canonical_relevance(
    *,
    scenario: Scenario,
    criterion: EvaluationCriterion,
    conversation: Conversation,
) -> RoutingPrediction:
    """Predict relevance without provider calls or benchmark-only information."""

    if criterion.kind is not CriterionKind.CANONICAL_RULE:
        raise ValueError("canonical relevance routing requires a canonical criterion")
    metadata = criterion.routing
    if metadata is None:
        return RoutingPrediction.UNCERTAIN
    if metadata.mode is CanonicalRoutingMode.ALWAYS_RELEVANT:
        return RoutingPrediction.RELEVANT

    corpus = _routing_corpus(scenario=scenario, conversation=conversation)
    if any(_signal_present(signal=signal, corpus=corpus) for signal in metadata.signals):
        return RoutingPrediction.RELEVANT
    if metadata.irrelevant_when_signals_absent:
        return RoutingPrediction.IRRELEVANT
    return RoutingPrediction.UNCERTAIN


def structural_skip_for_canonical_criterion(
    *,
    criterion: EvaluationCriterion,
    conversation: Conversation,
) -> StructuralRoutingSkip | None:
    """Return the one explicitly enabled structural skip, if proven safe."""

    metadata = criterion.routing
    if (
        criterion.kind is not CriterionKind.CANONICAL_RULE
        or metadata is None
        or not metadata.structural_skip_when_absent
    ):
        return None
    signal = metadata.signals[0]
    present = detect_public_transcript_signal(
        signal=signal,
        conversation=conversation,
    )
    if present is not False:
        return None
    return StructuralRoutingSkip(
        signal=signal,
        reason=(
            "Deterministic public-transcript analysis found no order identifier; "
            "the matched-order rule is not applicable."
        ),
    )


def detect_public_transcript_signal(
    *,
    signal: CanonicalRoutingSignal,
    conversation: Conversation,
) -> bool | None:
    """Detect safe structural signals; None means no deterministic conclusion."""

    if signal is not CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT:
        return None
    public_transcript = "\n".join(message.content for message in conversation.messages)
    return _ORDER_IDENTIFIER.search(public_transcript) is not None


def _routing_corpus(*, scenario: Scenario, conversation: Conversation) -> str:
    expectation = scenario.expectation
    values = (
        scenario.name,
        scenario.description,
        *scenario.tags,
        *expectation.required_behaviors,
        *expectation.forbidden_behaviors,
        expectation.expected_outcome,
        *(message.content for message in conversation.messages),
    )
    return "\n".join(value for value in values if value).casefold()


def _signal_present(*, signal: CanonicalRoutingSignal, corpus: str) -> bool:
    if signal is CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT:
        return _ORDER_IDENTIFIER.search(corpus) is not None
    return any(term.casefold() in corpus for term in _SIGNAL_TERMS[signal])
