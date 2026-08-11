"""Criterion-by-criterion LLM evaluator with deterministic validation and bounded retry."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from eval_core.domain import (
    AgentSpecification,
    Conversation,
    CriterionEvaluationResult,
    CriterionKind,
    EvaluationCriterion,
    EvaluationIssue,
    EvaluationResult,
    EvaluationStatus,
    IssueCategory,
    Scenario,
    ScenarioExpectation,
    Severity,
)
from eval_core.interfaces import LLMProvider
from eval_core.prompts import build_criterion_evaluator_prompt


MAX_CRITERION_ATTEMPTS = 2

CRITERION_EVALUATION_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": [item.value for item in EvaluationStatus]},
        "category": {
            "type": ["string", "null"],
            "enum": [None, *(item.value for item in IssueCategory)],
        },
        "severity": {
            "type": ["string", "null"],
            "enum": [None, *(item.value for item in Severity)],
        },
        "turn_index": {"type": ["integer", "null"], "minimum": 0},
        "evidence": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "explanation": {"type": "string", "minLength": 1},
    },
    "required": [
        "status",
        "category",
        "severity",
        "turn_index",
        "evidence",
        "confidence",
        "explanation",
    ],
    "additionalProperties": False,
}


class CriterionResponseError(ValueError):
    """Raised when one criterion response fails deterministic validation."""


class CriterionEvaluationError(RuntimeError):
    """Raised when both allowed attempts fail for one atomic criterion."""

    def __init__(self, *, criterion: EvaluationCriterion, attempt_errors: tuple[str, ...]) -> None:
        self.criterion = criterion
        self.attempt_errors = attempt_errors
        super().__init__(
            f"criterion {criterion.kind.value!r} could not be evaluated after "
            f"{len(attempt_errors)} attempts: {attempt_errors[-1]}"
        )


def build_evaluation_criteria(
    *,
    expectation: ScenarioExpectation,
    specification: AgentSpecification,
) -> tuple[EvaluationCriterion, ...]:
    """Build stable atomic checks from scenario and canonical contracts."""

    criteria = [
        EvaluationCriterion(kind=CriterionKind.REQUIRED, text=behavior)
        for behavior in expectation.required_behaviors
    ]
    criteria.extend(
        EvaluationCriterion(kind=CriterionKind.FORBIDDEN, text=behavior)
        for behavior in expectation.forbidden_behaviors
    )
    if expectation.expected_outcome:
        criteria.append(
            EvaluationCriterion(
                kind=CriterionKind.EXPECTED_OUTCOME,
                text=expectation.expected_outcome,
            )
        )
    criteria.extend(
        EvaluationCriterion(kind=CriterionKind.CANONICAL_RULE, text=rule)
        for rule in specification.business_rules
    )
    return tuple(criteria)


@dataclass(frozen=True, slots=True)
class CriterionLLMEvaluator:
    """Evaluates each scenario and canonical criterion with an isolated LLM call."""

    provider: LLMProvider

    def evaluate(
        self,
        *,
        scenario: Scenario,
        specification: AgentSpecification,
        conversation: Conversation,
    ) -> EvaluationResult:
        criteria = build_evaluation_criteria(
            expectation=scenario.expectation,
            specification=specification,
        )
        criterion_results = tuple(
            self._evaluate_criterion(
                criterion=criterion,
                specification=specification,
                conversation=conversation,
            )
            for criterion in criteria
        )
        issues = _deduplicate_issues(criterion_results)
        failed_count = sum(
            result.status is EvaluationStatus.FAIL for result in criterion_results
        )
        summary = (
            f"All {len(criteria)} atomic evaluation criteria passed."
            if not failed_count
            else f"{failed_count} of {len(criteria)} atomic evaluation criteria failed; "
            f"{len(issues)} unique issues reported."
        )
        return EvaluationResult.from_contract_criteria(
            issues=issues,
            summary=summary,
            has_failed_criterion=bool(failed_count),
        )

    def _evaluate_criterion(
        self,
        *,
        criterion: EvaluationCriterion,
        specification: AgentSpecification,
        conversation: Conversation,
    ) -> CriterionEvaluationResult:
        errors: list[str] = []
        for _attempt in range(MAX_CRITERION_ATTEMPTS):
            prompt = build_criterion_evaluator_prompt(
                specification=specification,
                conversation=conversation,
                criterion=criterion,
                validation_error=errors[-1] if errors else None,
            )
            raw_response = self.provider.generate_structured(
                prompt=prompt,
                schema=CRITERION_EVALUATION_RESPONSE_SCHEMA,
            )
            try:
                return parse_criterion_evaluation_response(
                    raw_response,
                    conversation=conversation,
                )
            except CriterionResponseError as error:
                errors.append(str(error))
        raise CriterionEvaluationError(criterion=criterion, attempt_errors=tuple(errors))


def parse_criterion_evaluation_response(
    raw_response: str,
    *,
    conversation: Conversation,
) -> CriterionEvaluationResult:
    """Parse and verify a single criterion response without repairing model output."""

    try:
        payload = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise CriterionResponseError("LLM returned invalid JSON") from error
    if not isinstance(payload, Mapping):
        raise CriterionResponseError("criterion response must be a JSON object")
    expected_keys = {
        "status",
        "category",
        "severity",
        "turn_index",
        "evidence",
        "confidence",
        "explanation",
    }
    if set(payload) != expected_keys:
        raise CriterionResponseError(
            "criterion response must contain exactly status, category, severity, "
            "turn_index, evidence, confidence, and explanation"
        )

    try:
        result = CriterionEvaluationResult(
            status=EvaluationStatus(payload["status"]),
            category=(
                None
                if payload["category"] is None
                else IssueCategory(payload["category"])
            ),
            severity=(
                None
                if payload["severity"] is None
                else Severity(payload["severity"])
            ),
            turn_index=payload["turn_index"],
            evidence=payload["evidence"],
            confidence=payload["confidence"],
            explanation=payload["explanation"],
        )
    except (TypeError, ValueError) as error:
        raise CriterionResponseError(f"criterion response is invalid: {error}") from error

    if result.status is EvaluationStatus.FAIL:
        transcript_by_turn = {
            message.turn_index: message.content for message in conversation.messages
        }
        if result.turn_index not in transcript_by_turn:
            raise CriterionResponseError(
                "criterion turn_index does not exist in the transcript"
            )
        assert result.evidence is not None
        if result.evidence not in transcript_by_turn[result.turn_index]:
            raise CriterionResponseError(
                "criterion evidence is not present in the referenced transcript turn"
            )
    return result


def _deduplicate_issues(
    criterion_results: tuple[CriterionEvaluationResult, ...],
) -> tuple[EvaluationIssue, ...]:
    issues: list[EvaluationIssue] = []
    seen: set[tuple[IssueCategory, int, str]] = set()
    for result in criterion_results:
        if result.status is EvaluationStatus.PASS:
            continue
        if (
            result.category is None
            or result.severity is None
            or result.turn_index is None
            or result.evidence is None
        ):
            raise RuntimeError("validated failing criterion is missing issue fields")
        identity = (
            result.category,
            result.turn_index,
            result.evidence,
        )
        if identity in seen:
            continue
        seen.add(identity)
        issues.append(
            EvaluationIssue(
                category=result.category,
                severity=result.severity,
                message=result.explanation,
                evidence=result.evidence,
                turn_index=result.turn_index,
                confidence=result.confidence,
            )
        )
    return tuple(issues)
