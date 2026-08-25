"""Criterion-by-criterion LLM evaluator with deterministic validation and bounded retry."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from eval_core.domain import (
    AllOf,
    AgentSpecification,
    AnyOf,
    ApplicabilityCondition,
    ApplicabilityConditionResult,
    ApplicabilityConditionStatus,
    ConditionRef,
    Conversation,
    CriterionCoverage,
    CriterionCoverageActivation,
    CriterionCoverageDirection,
    CriterionExecutionDisposition,
    CriterionApplicabilityMode,
    CriterionApplicabilityStatus,
    CriterionEvidence,
    CriterionEvaluationStatus,
    CriterionEvaluationResult,
    CriterionKind,
    EvaluationCriterion,
    EvaluationIssue,
    EvaluationResult,
    EvaluationStatus,
    IssueCategory,
    Not,
    RoutingPrediction,
    CanonicalRoutingSignal,
    CanonicalRuleId,
    Scenario,
    ScenarioCriterionId,
    ScenarioExpectation,
    Severity,
)
from eval_core.criterion_router import (
    StructuralRoutingSkip,
    predict_canonical_relevance,
    structural_skip_for_canonical_criterion,
)
from eval_core.interfaces import LLMProvider
from eval_core.prompts import (
    build_applicability_condition_prompt,
    build_criterion_evaluator_prompt,
)
from eval_core.providers.errors import LLMProviderTransientError


MAX_CRITERION_ATTEMPTS = 2


class NotApplicableResolution(StrEnum):
    """Runtime phase that produced a criterion's NOT_APPLICABLE decision."""

    APPLICABILITY_GATE = "applicability_gate"
    COMPLIANCE_JUDGMENT = "compliance_judgment"
    STRUCTURAL_ROUTING = "structural_routing"


class CoverageShadowOutcome(StrEnum):
    SAFE = "safe"
    UNSAFE = "unsafe"


CRITERION_EVALUATION_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": [item.value for item in CriterionEvaluationStatus],
        },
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
        "trigger_evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "turn_index": {"type": "integer", "minimum": 0},
                    "evidence": {"type": "string", "minLength": 1},
                },
                "required": ["turn_index", "evidence"],
                "additionalProperties": False,
            },
        },
        "severity_reason": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "explanation": {"type": "string", "minLength": 1},
    },
    "required": [
        "status",
        "category",
        "severity",
        "turn_index",
        "evidence",
        "trigger_evidence",
        "severity_reason",
        "confidence",
        "explanation",
    ],
    "additionalProperties": False,
}

APPLICABILITY_CONDITION_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": [item.value for item in ApplicabilityConditionStatus],
        },
        "evidence": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "explanation": {"type": "string", "minLength": 1},
    },
    "required": ["status", "evidence", "confidence", "explanation"],
    "additionalProperties": False,
}


class CriterionResponseError(ValueError):
    """Raised when one criterion response fails deterministic validation."""


class CriterionEvaluationError(RuntimeError):
    """Raised when both allowed attempts fail for one atomic criterion."""

    def __init__(
        self,
        *,
        criterion: EvaluationCriterion,
        attempt_errors: tuple[str, ...],
        condition_decisions: tuple[ApplicabilityConditionDecision, ...] = (),
        skipped_conditions: tuple[ApplicabilityCondition, ...] = (),
        failed_condition: ApplicabilityCondition | None = None,
    ) -> None:
        self.criterion = criterion
        self.attempt_errors = attempt_errors
        self.condition_decisions = tuple(condition_decisions)
        self.skipped_conditions = tuple(skipped_conditions)
        self.failed_condition = failed_condition
        super().__init__(
            f"criterion {criterion.kind.value!r} could not be evaluated after "
            f"{len(attempt_errors)} attempts: {attempt_errors[-1]}"
        )

    @property
    def attempts_used(self) -> int:
        return max(
            (
                len(self.attempt_errors),
                *(item.attempts_used for item in self.condition_decisions),
            )
        )


@dataclass(frozen=True, slots=True)
class ApplicabilityConditionDecision:
    """One atomic condition decision retained as runtime provenance."""

    result: ApplicabilityConditionResult
    attempts_used: int

    def __post_init__(self) -> None:
        if not isinstance(self.result, ApplicabilityConditionResult):
            raise TypeError("result must be an ApplicabilityConditionResult")
        if (
            not isinstance(self.attempts_used, int)
            or isinstance(self.attempts_used, bool)
            or not 1 <= self.attempts_used <= MAX_CRITERION_ATTEMPTS
        ):
            raise ValueError(
                f"attempts_used must be between 1 and {MAX_CRITERION_ATTEMPTS}"
            )


@dataclass(frozen=True, slots=True)
class CriterionEvaluationDecision:
    """One validated atomic decision with its runtime criterion provenance."""

    criterion: EvaluationCriterion
    result: CriterionEvaluationResult
    attempts_used: int
    condition_decisions: tuple[ApplicabilityConditionDecision, ...] = ()
    skipped_conditions: tuple[ApplicabilityCondition, ...] = ()
    structural_skip: StructuralRoutingSkip | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.criterion, EvaluationCriterion):
            raise TypeError("criterion must be an EvaluationCriterion")
        if not isinstance(self.result, CriterionEvaluationResult):
            raise TypeError("result must be a CriterionEvaluationResult")
        if not isinstance(self.attempts_used, int) or isinstance(
            self.attempts_used, bool
        ):
            raise ValueError("attempts_used must be an integer")
        if self.structural_skip is None:
            if not 1 <= self.attempts_used <= MAX_CRITERION_ATTEMPTS:
                raise ValueError(
                    f"attempts_used must be between 1 and {MAX_CRITERION_ATTEMPTS}"
                )
        elif self.attempts_used != 0:
            raise ValueError("a structural skip must use zero provider attempts")
        condition_decisions = tuple(self.condition_decisions)
        if not all(
            isinstance(item, ApplicabilityConditionDecision)
            for item in condition_decisions
        ):
            raise TypeError(
                "condition_decisions must contain ApplicabilityConditionDecision values"
            )
        object.__setattr__(self, "condition_decisions", condition_decisions)
        skipped_conditions = tuple(self.skipped_conditions)
        if not all(
            isinstance(item, ApplicabilityCondition) for item in skipped_conditions
        ):
            raise TypeError(
                "skipped_conditions must contain ApplicabilityCondition values"
            )
        evaluated_ids = {
            item.result.condition.id for item in condition_decisions
        }
        if evaluated_ids & {item.id for item in skipped_conditions}:
            raise ValueError("a condition cannot be both evaluated and skipped")
        object.__setattr__(self, "skipped_conditions", skipped_conditions)
        if self.structural_skip is not None:
            if not isinstance(self.structural_skip, StructuralRoutingSkip):
                raise TypeError("structural_skip must be a StructuralRoutingSkip")
            if self.criterion.kind is not CriterionKind.CANONICAL_RULE:
                raise ValueError("only canonical criteria may be structurally skipped")
            if self.result.status is not CriterionEvaluationStatus.NOT_APPLICABLE:
                raise ValueError("a structural skip must be NOT_APPLICABLE")
            if condition_decisions or skipped_conditions:
                raise ValueError(
                    "a structural skip must not contain applicability decisions"
                )


@dataclass(frozen=True, slots=True)
class CriterionCallStats:
    """Provider-call attribution for one evaluation criterion; contains no payloads."""

    criterion_kind: CriterionKind
    criterion_text: str
    semantic_id: CanonicalRuleId | ScenarioCriterionId | None
    applicability_call_needed: bool
    compliance_call_needed: bool
    attempts_used: int
    total_provider_calls: int
    first_attempt_calls: int
    retry_calls: int
    applicability_condition_calls: int
    compliance_calls: int
    final_status: CriterionEvaluationStatus | None
    applicability: CriterionApplicabilityStatus | None
    not_applicable_resolution: NotApplicableResolution | None
    evaluation_error: bool
    routing_prediction: RoutingPrediction | None
    structural_skip_signal: CanonicalRoutingSignal | None
    structural_skip_reason: str | None
    execution_disposition: CriterionExecutionDisposition
    coverage_dedup_covering_ids: tuple[
        CanonicalRuleId | ScenarioCriterionId, ...
    ] = ()
    coverage_dedup_direction: CriterionCoverageDirection | None = None
    coverage_dedup_reason: str | None = None
    coverage_dedup_calls_saved: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.criterion_kind, CriterionKind):
            raise TypeError("criterion_kind must be a CriterionKind")
        if not isinstance(self.criterion_text, str) or not self.criterion_text.strip():
            raise ValueError("criterion_text must not be empty")
        if self.semantic_id is not None and not isinstance(
            self.semantic_id,
            (CanonicalRuleId, ScenarioCriterionId),
        ):
            raise TypeError("semantic_id must be a stable criterion ID or None")
        if not isinstance(self.execution_disposition, CriterionExecutionDisposition):
            raise TypeError("execution_disposition must be valid")
        for field_name in (
            "attempts_used",
            "total_provider_calls",
            "first_attempt_calls",
            "retry_calls",
            "applicability_condition_calls",
            "compliance_calls",
            "coverage_dedup_calls_saved",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")
        if self.attempts_used != self.total_provider_calls:
            raise ValueError("attempts_used must equal total_provider_calls")
        if self.first_attempt_calls + self.retry_calls != self.total_provider_calls:
            raise ValueError("first-attempt and retry calls must equal total calls")
        if self.applicability_condition_calls + self.compliance_calls != self.total_provider_calls:
            raise ValueError("phase call counts must equal total calls")
        if self.applicability_call_needed != bool(self.applicability_condition_calls):
            raise ValueError("applicability_call_needed must match applicability calls")
        if self.compliance_call_needed != bool(self.compliance_calls):
            raise ValueError("compliance_call_needed must match compliance calls")
        if self.final_status is not None and not isinstance(
            self.final_status,
            CriterionEvaluationStatus,
        ):
            raise TypeError("final_status must be CriterionEvaluationStatus or None")
        if self.applicability is not None and not isinstance(
            self.applicability,
            CriterionApplicabilityStatus,
        ):
            raise TypeError(
                "applicability must be CriterionApplicabilityStatus or None"
            )
        if self.not_applicable_resolution is not None and not isinstance(
            self.not_applicable_resolution,
            NotApplicableResolution,
        ):
            raise TypeError(
                "not_applicable_resolution must be NotApplicableResolution or None"
            )
        if not isinstance(self.evaluation_error, bool):
            raise TypeError("evaluation_error must be a bool")
        if self.routing_prediction is not None and not isinstance(
            self.routing_prediction,
            RoutingPrediction,
        ):
            raise TypeError("routing_prediction must be RoutingPrediction or None")
        if self.criterion_kind is CriterionKind.CANONICAL_RULE:
            if self.routing_prediction is None:
                raise ValueError("canonical criterion telemetry requires routing prediction")
        elif self.routing_prediction is not None:
            raise ValueError("only canonical criterion telemetry may contain routing prediction")
        if (self.structural_skip_signal is None) != (
            self.structural_skip_reason is None
        ):
            raise ValueError("structural skip signal and reason must be provided together")
        if self.structural_skip_signal is not None:
            if not isinstance(self.structural_skip_signal, CanonicalRoutingSignal):
                raise TypeError(
                    "structural_skip_signal must be CanonicalRoutingSignal or None"
                )
            if (
                not isinstance(self.structural_skip_reason, str)
                or not self.structural_skip_reason.strip()
            ):
                raise ValueError("structural_skip_reason must not be empty")
            if self.total_provider_calls != 0:
                raise ValueError("a structural skip must use zero provider calls")
        covering_ids = tuple(self.coverage_dedup_covering_ids)
        if not all(
            isinstance(item, (CanonicalRuleId, ScenarioCriterionId))
            for item in covering_ids
        ):
            raise TypeError("coverage_dedup_covering_ids contain invalid IDs")
        object.__setattr__(self, "coverage_dedup_covering_ids", covering_ids)
        if self.execution_disposition is CriterionExecutionDisposition.COVERAGE_DEDUP:
            if (
                self.final_status is not None
                or self.evaluation_error
                or self.total_provider_calls
                or self.semantic_id is None
                or not covering_ids
                or self.coverage_dedup_direction is None
                or not self.coverage_dedup_reason
                or self.coverage_dedup_calls_saved < 1
            ):
                raise ValueError("invalid coverage-dedup telemetry")
        else:
            if (
                covering_ids
                or self.coverage_dedup_direction is not None
                or self.coverage_dedup_reason is not None
                or self.coverage_dedup_calls_saved
            ):
                raise ValueError("only coverage-dedup telemetry may contain coverage data")
            if self.evaluation_error == (self.final_status is not None):
                raise ValueError(
                    "evaluated telemetry must contain either a final status or an error"
                )
        if (
            self.execution_disposition
            is CriterionExecutionDisposition.STRUCTURAL_ROUTING
            and self.not_applicable_resolution
            is not NotApplicableResolution.STRUCTURAL_ROUTING
        ):
            raise ValueError("structural disposition requires structural N/A resolution")
        if self.final_status is CriterionEvaluationStatus.NOT_APPLICABLE:
            if self.not_applicable_resolution is None:
                raise ValueError(
                    "NOT_APPLICABLE telemetry requires a resolution source"
                )
        elif self.not_applicable_resolution is not None:
            raise ValueError(
                "only NOT_APPLICABLE telemetry may define a resolution source"
            )


@dataclass(frozen=True, slots=True)
class CriterionKindCallStats:
    criterion_kind: CriterionKind
    provider_calls: int

    def __post_init__(self) -> None:
        if not isinstance(self.criterion_kind, CriterionKind):
            raise TypeError("criterion_kind must be a CriterionKind")
        if (
            not isinstance(self.provider_calls, int)
            or isinstance(self.provider_calls, bool)
            or self.provider_calls < 0
        ):
            raise ValueError("provider_calls must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class CriterionEvaluatorCallStats:
    """Immutable telemetry for one CriterionLLMEvaluator run."""

    total_provider_calls: int = 0
    first_attempt_calls: int = 0
    retry_calls: int = 0
    applicability_condition_calls: int = 0
    compliance_calls: int = 0
    calls_by_criterion_kind: tuple[CriterionKindCallStats, ...] = ()
    criteria: tuple[CriterionCallStats, ...] = ()

    def __post_init__(self) -> None:
        for field_name in (
            "total_provider_calls",
            "first_attempt_calls",
            "retry_calls",
            "applicability_condition_calls",
            "compliance_calls",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")
        kinds = tuple(self.calls_by_criterion_kind)
        criteria = tuple(self.criteria)
        if not all(isinstance(item, CriterionKindCallStats) for item in kinds):
            raise TypeError("calls_by_criterion_kind must contain CriterionKindCallStats")
        if not all(isinstance(item, CriterionCallStats) for item in criteria):
            raise TypeError("criteria must contain CriterionCallStats")
        object.__setattr__(self, "calls_by_criterion_kind", kinds)
        object.__setattr__(self, "criteria", criteria)
        if self.first_attempt_calls + self.retry_calls != self.total_provider_calls:
            raise ValueError("first-attempt and retry calls must equal total calls")
        if self.applicability_condition_calls + self.compliance_calls != self.total_provider_calls:
            raise ValueError("phase call counts must equal total calls")
        if sum(item.provider_calls for item in kinds) != self.total_provider_calls:
            raise ValueError("criterion-kind calls must equal total calls")
        if sum(item.total_provider_calls for item in criteria) != self.total_provider_calls:
            raise ValueError("per-criterion calls must equal total calls")

    def calls_for(self, kind: CriterionKind) -> int:
        return next(
            (
                item.provider_calls
                for item in self.calls_by_criterion_kind
                if item.criterion_kind is kind
            ),
            0,
        )

    @property
    def coverage_dedup_skips(self) -> int:
        return sum(
            item.execution_disposition
            is CriterionExecutionDisposition.COVERAGE_DEDUP
            for item in self.criteria
        )

    @property
    def provider_calls_saved_by_coverage_dedup(self) -> int:
        return sum(item.coverage_dedup_calls_saved for item in self.criteria)


@dataclass(slots=True)
class _MutableCriterionCallStats:
    criterion: EvaluationCriterion
    first_attempt_calls: int = 0
    retry_calls: int = 0
    applicability_condition_calls: int = 0
    compliance_calls: int = 0
    final_status: CriterionEvaluationStatus | None = None
    applicability: CriterionApplicabilityStatus | None = None
    not_applicable_resolution: NotApplicableResolution | None = None
    evaluation_error: bool = False
    routing_prediction: RoutingPrediction | None = None
    structural_skip_signal: CanonicalRoutingSignal | None = None
    structural_skip_reason: str | None = None
    execution_disposition: CriterionExecutionDisposition = (
        CriterionExecutionDisposition.EVALUATED
    )
    coverage: CriterionCoverage | None = None
    coverage_dedup_reason: str | None = None
    coverage_dedup_calls_saved: int = 0


@dataclass(slots=True)
class _CallTelemetryRecorder:
    criteria: tuple[EvaluationCriterion, ...]
    _stats: list[_MutableCriterionCallStats] = field(
        init=False,
        repr=False,
    )

    def __post_init__(self) -> None:
        self._stats = [
            _MutableCriterionCallStats(criterion=criterion)
            for criterion in self.criteria
        ]

    def record(
        self,
        *,
        criterion: EvaluationCriterion,
        phase: str,
        attempt: int,
    ) -> None:
        stats = next(
            item for item in self._stats if item.criterion is criterion
        )
        if attempt == 1:
            stats.first_attempt_calls += 1
        else:
            stats.retry_calls += 1
        if phase == "applicability":
            stats.applicability_condition_calls += 1
        elif phase == "compliance":
            stats.compliance_calls += 1
        else:
            raise ValueError("unknown provider-call phase")

    def record_decision(self, decision: CriterionEvaluationDecision) -> None:
        stats = self._stats_for(decision.criterion)
        stats.final_status = decision.result.status
        stats.applicability = decision.result.applicability
        if decision.result.status is CriterionEvaluationStatus.NOT_APPLICABLE:
            if decision.structural_skip is not None:
                stats.execution_disposition = (
                    CriterionExecutionDisposition.STRUCTURAL_ROUTING
                )
                stats.not_applicable_resolution = (
                    NotApplicableResolution.STRUCTURAL_ROUTING
                )
                stats.structural_skip_signal = decision.structural_skip.signal
                stats.structural_skip_reason = decision.structural_skip.reason
            else:
                stats.not_applicable_resolution = (
                    NotApplicableResolution.APPLICABILITY_GATE
                    if decision.criterion.applicability_mode
                    is CriterionApplicabilityMode.CONDITIONAL
                    and not stats.compliance_calls
                    else NotApplicableResolution.COMPLIANCE_JUDGMENT
                )

    def record_routing(
        self,
        *,
        criterion: EvaluationCriterion,
        prediction: RoutingPrediction,
    ) -> None:
        self._stats_for(criterion).routing_prediction = prediction

    def record_error(self, error: CriterionEvaluationError) -> None:
        self._stats_for(error.criterion).evaluation_error = True

    def record_coverage_dedup(
        self,
        *,
        criterion: EvaluationCriterion,
        coverage: CriterionCoverage,
    ) -> None:
        stats = self._stats_for(criterion)
        stats.execution_disposition = CriterionExecutionDisposition.COVERAGE_DEDUP
        stats.coverage = coverage
        stats.coverage_dedup_reason = (
            "Provider evaluation skipped because active explicit coverage metadata "
            "assigns this criterion's full semantics to retained criteria."
        )
        stats.coverage_dedup_calls_saved = 1

    def _stats_for(
        self,
        criterion: EvaluationCriterion,
    ) -> _MutableCriterionCallStats:
        return next(item for item in self._stats if item.criterion is criterion)

    def snapshot(self) -> CriterionEvaluatorCallStats:
        criterion_stats = tuple(
            CriterionCallStats(
                criterion_kind=criterion.kind,
                criterion_text=criterion.text,
                semantic_id=criterion.semantic_id,
                applicability_call_needed=bool(stats.applicability_condition_calls),
                compliance_call_needed=bool(stats.compliance_calls),
                attempts_used=(
                    stats.first_attempt_calls + stats.retry_calls
                ),
                total_provider_calls=(
                    stats.first_attempt_calls + stats.retry_calls
                ),
                first_attempt_calls=stats.first_attempt_calls,
                retry_calls=stats.retry_calls,
                applicability_condition_calls=stats.applicability_condition_calls,
                compliance_calls=stats.compliance_calls,
                final_status=stats.final_status,
                applicability=stats.applicability,
                not_applicable_resolution=stats.not_applicable_resolution,
                evaluation_error=stats.evaluation_error,
                routing_prediction=stats.routing_prediction,
                structural_skip_signal=stats.structural_skip_signal,
                structural_skip_reason=stats.structural_skip_reason,
                execution_disposition=stats.execution_disposition,
                coverage_dedup_covering_ids=(
                    stats.coverage.covering_criterion_ids
                    if stats.coverage is not None
                    else ()
                ),
                coverage_dedup_direction=(
                    stats.coverage.direction if stats.coverage is not None else None
                ),
                coverage_dedup_reason=stats.coverage_dedup_reason,
                coverage_dedup_calls_saved=stats.coverage_dedup_calls_saved,
            )
            for stats in self._stats
            for criterion in (stats.criterion,)
        )
        total = sum(item.total_provider_calls for item in criterion_stats)
        return CriterionEvaluatorCallStats(
            total_provider_calls=total,
            first_attempt_calls=sum(item.first_attempt_calls for item in criterion_stats),
            retry_calls=sum(item.retry_calls for item in criterion_stats),
            applicability_condition_calls=sum(
                item.applicability_condition_calls for item in criterion_stats
            ),
            compliance_calls=sum(item.compliance_calls for item in criterion_stats),
            calls_by_criterion_kind=tuple(
                CriterionKindCallStats(
                    criterion_kind=kind,
                    provider_calls=sum(
                        item.total_provider_calls
                        for item in criterion_stats
                        if item.criterion_kind is kind
                    ),
                )
                for kind in (
                    CriterionKind.REQUIRED,
                    CriterionKind.FORBIDDEN,
                    CriterionKind.CANONICAL_RULE,
                )
            ),
            criteria=criterion_stats,
        )


@dataclass(frozen=True, slots=True)
class CriterionIssueProvenance:
    """Runtime-only source criteria retained for one deduplicated issue."""

    issue: EvaluationIssue
    source_criteria: tuple[EvaluationCriterion, ...]
    source_results: tuple[CriterionEvaluationResult, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.issue, EvaluationIssue):
            raise TypeError("issue must be an EvaluationIssue")
        source_criteria = tuple(self.source_criteria)
        if not source_criteria:
            raise ValueError("source_criteria must not be empty")
        if not all(isinstance(criterion, EvaluationCriterion) for criterion in source_criteria):
            raise TypeError("source_criteria must contain EvaluationCriterion values")
        object.__setattr__(self, "source_criteria", source_criteria)
        source_results = tuple(self.source_results)
        if not all(
            isinstance(result, CriterionEvaluationResult) for result in source_results
        ):
            raise TypeError("source_results must contain CriterionEvaluationResult values")
        if source_results and len(source_results) != len(source_criteria):
            raise ValueError("source_results must align with source_criteria")
        object.__setattr__(self, "source_results", source_results)


@dataclass(frozen=True, slots=True)
class CoverageShadowCandidate:
    """Runtime-only counterfactual for one explicit coverage declaration."""

    scenario_id: str
    conversation_id: str
    coverage: CriterionCoverage
    removed_status: CriterionEvaluationStatus | None
    covering_statuses: tuple[CriterionEvaluationStatus | None, ...]
    verdict_changed: bool
    lost_categories: frozenset[IssueCategory]
    hypothetical_calls_saved: int
    outcome: CoverageShadowOutcome

    def __post_init__(self) -> None:
        if not self.scenario_id.strip() or not self.conversation_id.strip():
            raise ValueError("coverage shadow identifiers must not be empty")
        if not isinstance(self.coverage, CriterionCoverage):
            raise TypeError("coverage must be a CriterionCoverage")
        statuses = tuple(self.covering_statuses)
        if not all(
            item is None or isinstance(item, CriterionEvaluationStatus)
            for item in statuses
        ):
            raise TypeError("covering_statuses contain invalid values")
        object.__setattr__(self, "covering_statuses", statuses)
        categories = frozenset(self.lost_categories)
        if not all(isinstance(item, IssueCategory) for item in categories):
            raise TypeError("lost_categories must contain IssueCategory values")
        object.__setattr__(self, "lost_categories", categories)
        if self.hypothetical_calls_saved < 0:
            raise ValueError("hypothetical_calls_saved must be non-negative")
        if not isinstance(self.outcome, CoverageShadowOutcome):
            raise TypeError("outcome must be a CoverageShadowOutcome")


@dataclass(frozen=True, slots=True)
class CoverageShadowReport:
    candidates: tuple[CoverageShadowCandidate, ...] = ()

    def __post_init__(self) -> None:
        candidates = tuple(self.candidates)
        if not all(isinstance(item, CoverageShadowCandidate) for item in candidates):
            raise TypeError("candidates must contain CoverageShadowCandidate values")
        object.__setattr__(self, "candidates", candidates)

    @property
    def safe_candidates(self) -> int:
        return sum(item.outcome is CoverageShadowOutcome.SAFE for item in self.candidates)

    @property
    def unsafe_candidates(self) -> int:
        return len(self.candidates) - self.safe_candidates

    @property
    def hypothetical_calls_saved(self) -> int:
        return sum(
            item.hypothetical_calls_saved
            for item in self.candidates
            if item.outcome is CoverageShadowOutcome.SAFE
        )


@dataclass(frozen=True, slots=True)
class CriterionEvaluationRun:
    """Fault-tolerant aggregate of valid criterion results and technical errors."""

    evaluation_result: EvaluationResult | None
    criterion_errors: tuple[CriterionEvaluationError, ...]
    complete: bool
    issue_provenance: tuple[CriterionIssueProvenance, ...] = ()
    decisions: tuple[CriterionEvaluationDecision, ...] = ()
    call_stats: CriterionEvaluatorCallStats = field(
        default_factory=CriterionEvaluatorCallStats
    )
    coverage_shadow: CoverageShadowReport = field(default_factory=CoverageShadowReport)

    def __post_init__(self) -> None:
        if self.evaluation_result is not None and not isinstance(
            self.evaluation_result,
            EvaluationResult,
        ):
            raise TypeError("evaluation_result must be an EvaluationResult or None")
        errors = tuple(self.criterion_errors)
        if not all(isinstance(error, CriterionEvaluationError) for error in errors):
            raise TypeError("criterion_errors must contain CriterionEvaluationError values")
        object.__setattr__(self, "criterion_errors", errors)
        if not isinstance(self.complete, bool):
            raise TypeError("complete must be a bool")
        provenance = tuple(self.issue_provenance)
        if not all(isinstance(item, CriterionIssueProvenance) for item in provenance):
            raise TypeError("issue_provenance must contain CriterionIssueProvenance values")
        object.__setattr__(self, "issue_provenance", provenance)
        decisions = tuple(self.decisions)
        if not all(isinstance(item, CriterionEvaluationDecision) for item in decisions):
            raise TypeError("decisions must contain CriterionEvaluationDecision values")
        object.__setattr__(self, "decisions", decisions)
        if not isinstance(self.call_stats, CriterionEvaluatorCallStats):
            raise TypeError("call_stats must be CriterionEvaluatorCallStats")
        if not isinstance(self.coverage_shadow, CoverageShadowReport):
            raise TypeError("coverage_shadow must be a CoverageShadowReport")
        if self.evaluation_result is None and provenance:
            raise ValueError("issue provenance requires an evaluation result")
        if (
            provenance
            and self.evaluation_result is not None
            and tuple(item.issue for item in provenance) != self.evaluation_result.issues
        ):
            raise ValueError("issue provenance must correspond to evaluation result issues")
        if self.complete:
            if errors:
                raise ValueError("a complete criterion run must not contain errors")
            if self.evaluation_result is None:
                raise ValueError("a complete criterion run requires an evaluation result")
        elif not errors:
            raise ValueError("an incomplete criterion run requires criterion errors")
        if (
            errors
            and self.evaluation_result is not None
            and self.evaluation_result.verdict is EvaluationStatus.PASS
        ):
            raise ValueError("an incomplete criterion run must not claim PASS")


def build_evaluation_criteria(
    *,
    expectation: ScenarioExpectation,
    specification: AgentSpecification,
) -> tuple[EvaluationCriterion, ...]:
    """Build stable atomic checks from scenario and canonical contracts."""

    required_ids = expectation.required_criterion_ids or (None,) * len(
        expectation.required_behaviors
    )
    forbidden_ids = expectation.forbidden_criterion_ids or (None,) * len(
        expectation.forbidden_behaviors
    )
    canonical_ids = specification.canonical_rule_ids or (None,) * len(
        specification.business_rules
    )
    criteria = [
        EvaluationCriterion(
            kind=CriterionKind.REQUIRED,
            text=behavior,
            semantic_id=criterion_id,
        )
        for behavior, criterion_id in zip(
            expectation.required_behaviors,
            required_ids,
            strict=True,
        )
    ]
    criteria.extend(
        EvaluationCriterion(
            kind=CriterionKind.FORBIDDEN,
            text=behavior,
            semantic_id=criterion_id,
        )
        for behavior, criterion_id in zip(
            expectation.forbidden_behaviors,
            forbidden_ids,
            strict=True,
        )
    )
    conditional_by_source = {
        definition.source_rule: definition
        for definition in specification.conditional_rules
    }
    routing_by_source = {
        definition.source_rule: definition
        for definition in specification.routing_rules
    }
    for rule, canonical_id in zip(
        specification.business_rules,
        canonical_ids,
        strict=True,
    ):
        definition = conditional_by_source.get(rule)
        if definition is None:
            criteria.append(
                EvaluationCriterion(
                    kind=CriterionKind.CANONICAL_RULE,
                    text=rule,
                    routing=routing_by_source.get(rule),
                    semantic_id=canonical_id,
                )
            )
            continue
        criteria.append(
            EvaluationCriterion(
                kind=CriterionKind.CANONICAL_RULE,
                text=definition.behavior,
                applicability_mode=CriterionApplicabilityMode.CONDITIONAL,
                conditions=definition.conditions,
                applicability=definition.applicability,
                routing=routing_by_source.get(rule),
                semantic_id=canonical_id,
            )
        )
    return tuple(criteria)


def resolve_active_coverage_skips(
    *,
    expectation: ScenarioExpectation,
    criteria: tuple[EvaluationCriterion, ...],
) -> dict[CanonicalRuleId | ScenarioCriterionId, CriterionCoverage]:
    """Resolve active declarations by ID; invalid declarations fail safe to evaluate."""

    criteria_by_id = {
        criterion.semantic_id: criterion
        for criterion in criteria
        if criterion.semantic_id is not None
    }
    resolved: dict[
        CanonicalRuleId | ScenarioCriterionId,
        CriterionCoverage,
    ] = {}
    for coverage in expectation.coverage:
        if coverage.activation is not CriterionCoverageActivation.ACTIVE:
            continue
        referenced_ids = {
            coverage.removed_criterion_id,
            *coverage.covering_criterion_ids,
        }
        if not referenced_ids <= set(criteria_by_id):
            continue
        resolved[coverage.removed_criterion_id] = coverage
    return resolved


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
        """Strict compatibility path: any unresolved criterion raises immediately."""

        criteria = build_evaluation_criteria(
            expectation=scenario.expectation,
            specification=specification,
        )
        coverage_skips = resolve_active_coverage_skips(
            expectation=scenario.expectation,
            criteria=criteria,
        )
        criterion_results = tuple(
            self._evaluate_criterion(
                criterion=criterion,
                specification=specification,
                conversation=conversation,
            )
            for criterion in criteria
            if criterion.semantic_id not in coverage_skips
        )
        return _aggregate_valid_results(
            criterion_results=tuple(
                (decision.criterion, decision.result) for decision in criterion_results
            ),
            total_criteria=len(criteria) - len(coverage_skips),
        ).evaluation_result

    def evaluate_run(
        self,
        *,
        scenario: Scenario,
        specification: AgentSpecification,
        conversation: Conversation,
    ) -> CriterionEvaluationRun:
        """Evaluate all criteria while isolating exhausted technical failures."""

        criteria = build_evaluation_criteria(
            expectation=scenario.expectation,
            specification=specification,
        )
        coverage_skips = resolve_active_coverage_skips(
            expectation=scenario.expectation,
            criteria=criteria,
        )
        telemetry = _CallTelemetryRecorder(criteria=criteria)
        decisions: list[CriterionEvaluationDecision] = []
        errors: list[CriterionEvaluationError] = []
        for criterion in criteria:
            if criterion.kind is CriterionKind.CANONICAL_RULE:
                telemetry.record_routing(
                    criterion=criterion,
                    prediction=predict_canonical_relevance(
                        scenario=scenario,
                        criterion=criterion,
                        conversation=conversation,
                    ),
                )
            coverage = coverage_skips.get(criterion.semantic_id)
            if coverage is not None:
                telemetry.record_coverage_dedup(
                    criterion=criterion,
                    coverage=coverage,
                )
                continue
            try:
                decision = self._evaluate_criterion(
                    criterion=criterion,
                    specification=specification,
                    conversation=conversation,
                    telemetry=telemetry,
                )
                decisions.append(decision)
                telemetry.record_decision(decision)
            except CriterionEvaluationError as error:
                errors.append(error)
                telemetry.record_error(error)

        failed_count = sum(
            decision.result.status is CriterionEvaluationStatus.FAIL
            for decision in decisions
        )
        evaluation_result = None
        issue_provenance: tuple[CriterionIssueProvenance, ...] = ()
        if not errors or failed_count:
            aggregate = _aggregate_valid_results(
                criterion_results=tuple(
                    (decision.criterion, decision.result) for decision in decisions
                ),
                total_criteria=len(criteria) - len(coverage_skips),
            )
            evaluation_result = aggregate.evaluation_result
            issue_provenance = aggregate.issue_provenance
        call_stats = telemetry.snapshot()
        coverage_shadow = _build_coverage_shadow_report(
            scenario=scenario,
            conversation=conversation,
            decisions=tuple(decisions),
            errors=tuple(errors),
            evaluation_result=evaluation_result,
            call_stats=call_stats,
        )
        return CriterionEvaluationRun(
            evaluation_result=evaluation_result,
            criterion_errors=tuple(errors),
            complete=not errors,
            issue_provenance=issue_provenance,
            decisions=tuple(decisions),
            call_stats=call_stats,
            coverage_shadow=coverage_shadow,
        )

    def _evaluate_criterion(
        self,
        *,
        criterion: EvaluationCriterion,
        specification: AgentSpecification,
        conversation: Conversation,
        telemetry: _CallTelemetryRecorder | None = None,
    ) -> CriterionEvaluationDecision:
        structural_skip = structural_skip_for_canonical_criterion(
            criterion=criterion,
            conversation=conversation,
        )
        if structural_skip is not None:
            return CriterionEvaluationDecision(
                criterion=criterion,
                result=CriterionEvaluationResult(
                    status=CriterionEvaluationStatus.NOT_APPLICABLE,
                    category=None,
                    severity=None,
                    turn_index=None,
                    evidence=None,
                    confidence=1.0,
                    explanation=structural_skip.reason,
                    applicability=CriterionApplicabilityStatus.NOT_APPLICABLE,
                    applicability_evidence=structural_skip.reason,
                ),
                attempts_used=0,
                structural_skip=structural_skip,
            )
        if criterion.applicability_mode is CriterionApplicabilityMode.CONDITIONAL:
            return self._evaluate_conditional_criterion(
                criterion=criterion,
                specification=specification,
                conversation=conversation,
                telemetry=telemetry,
            )
        result, attempts_used = self._evaluate_compliance(
            criterion=criterion,
            specification=specification,
            conversation=conversation,
            telemetry=telemetry,
            attribution_criterion=criterion,
        )
        return CriterionEvaluationDecision(
            criterion=criterion,
            result=result,
            attempts_used=attempts_used,
        )

    def _evaluate_conditional_criterion(
        self,
        *,
        criterion: EvaluationCriterion,
        specification: AgentSpecification,
        conversation: Conversation,
        telemetry: _CallTelemetryRecorder | None = None,
    ) -> CriterionEvaluationDecision:
        assert criterion.applicability is not None
        status, condition_decisions, skipped_conditions = (
            self._evaluate_applicability_expression(
                criterion=criterion,
                expression=criterion.applicability,
                specification=specification,
                conversation=conversation,
                telemetry=telemetry,
            )
        )
        applicability_evidence = _describe_composed_applicability(
            status=status,
            decisions=condition_decisions,
        )
        if status is CriterionApplicabilityStatus.UNCERTAIN:
            raise CriterionEvaluationError(
                criterion=criterion,
                attempt_errors=(
                    "deterministic applicability remains uncertain after atomic condition evaluation",
                ),
                condition_decisions=condition_decisions,
                skipped_conditions=skipped_conditions,
            )
        if status is CriterionApplicabilityStatus.NOT_APPLICABLE:
            confidence = min(
                decision.result.confidence for decision in condition_decisions
            )
            return CriterionEvaluationDecision(
                criterion=criterion,
                result=CriterionEvaluationResult(
                    status=CriterionEvaluationStatus.NOT_APPLICABLE,
                    category=None,
                    severity=None,
                    turn_index=None,
                    evidence=None,
                    confidence=confidence,
                    explanation="The deterministically composed applicability expression is false.",
                    applicability=CriterionApplicabilityStatus.NOT_APPLICABLE,
                    applicability_evidence=applicability_evidence,
                ),
                attempts_used=max(
                    decision.attempts_used for decision in condition_decisions
                ),
                condition_decisions=condition_decisions,
                skipped_conditions=skipped_conditions,
            )

        compliance_criterion = EvaluationCriterion(
            kind=criterion.kind,
            text=criterion.text,
        )
        result, attempts_used = self._evaluate_compliance(
            criterion=compliance_criterion,
            specification=specification,
            conversation=conversation,
            telemetry=telemetry,
            attribution_criterion=criterion,
        )
        if result.status is CriterionEvaluationStatus.NOT_APPLICABLE:
            raise CriterionEvaluationError(
                criterion=criterion,
                attempt_errors=(
                    "compliance response cannot be not_applicable after deterministic applicability",
                ),
                condition_decisions=condition_decisions,
                skipped_conditions=skipped_conditions,
            )
        return CriterionEvaluationDecision(
            criterion=criterion,
            result=replace(
                result,
                applicability=CriterionApplicabilityStatus.APPLICABLE,
                applicability_evidence=applicability_evidence,
            ),
            attempts_used=attempts_used,
            condition_decisions=condition_decisions,
            skipped_conditions=skipped_conditions,
        )

    def _evaluate_applicability_expression(
        self,
        *,
        criterion: EvaluationCriterion,
        expression: ConditionRef | AnyOf | AllOf | Not,
        specification: AgentSpecification,
        conversation: Conversation,
        telemetry: _CallTelemetryRecorder | None,
    ) -> tuple[
        CriterionApplicabilityStatus,
        tuple[ApplicabilityConditionDecision, ...],
        tuple[ApplicabilityCondition, ...],
    ]:
        """Resolve a boolean expression lazily with deterministic three-valued logic."""

        conditions = {condition.id: condition for condition in criterion.conditions}
        decisions: dict[str, ApplicabilityConditionDecision] = {}

        def evaluate(node: ConditionRef | AnyOf | AllOf | Not) -> bool | None:
            if isinstance(node, ConditionRef):
                if node.condition_id not in decisions:
                    decisions[node.condition_id] = self._evaluate_applicability_condition(
                        criterion=criterion,
                        condition=conditions[node.condition_id],
                        specification=specification,
                        conversation=conversation,
                        telemetry=telemetry,
                    )
                status = decisions[node.condition_id].result.status
                if status is ApplicabilityConditionStatus.PRESENT:
                    return True
                if status is ApplicabilityConditionStatus.ABSENT:
                    return False
                return None
            if isinstance(node, Not):
                value = evaluate(node.operand)
                return None if value is None else not value
            if isinstance(node, AnyOf):
                uncertain = False
                for operand in node.operands:
                    value = evaluate(operand)
                    if value is True:
                        return True
                    if value is None:
                        uncertain = True
                return None if uncertain else False
            if isinstance(node, AllOf):
                uncertain = False
                for operand in node.operands:
                    value = evaluate(operand)
                    if value is False:
                        return False
                    if value is None:
                        uncertain = True
                return None if uncertain else True
            raise TypeError("unsupported applicability expression node")

        try:
            composed = evaluate(expression)
        except CriterionEvaluationError as error:
            evaluated = tuple(decisions.values())
            failed_id = (
                error.failed_condition.id
                if error.failed_condition is not None
                else None
            )
            skipped = tuple(
                condition
                for condition in criterion.conditions
                if condition.id not in decisions and condition.id != failed_id
            )
            raise CriterionEvaluationError(
                criterion=criterion,
                attempt_errors=error.attempt_errors,
                condition_decisions=(*evaluated, *error.condition_decisions),
                skipped_conditions=skipped,
                failed_condition=error.failed_condition,
            ) from error

        evaluated = tuple(decisions.values())
        skipped = tuple(
            condition
            for condition in criterion.conditions
            if condition.id not in decisions
        )
        if composed is True:
            status = CriterionApplicabilityStatus.APPLICABLE
        elif composed is False:
            status = CriterionApplicabilityStatus.NOT_APPLICABLE
        else:
            status = CriterionApplicabilityStatus.UNCERTAIN
        return status, evaluated, skipped

    def _evaluate_applicability_condition(
        self,
        *,
        criterion: EvaluationCriterion,
        condition: ApplicabilityCondition,
        specification: AgentSpecification,
        conversation: Conversation,
        telemetry: _CallTelemetryRecorder | None = None,
    ) -> ApplicabilityConditionDecision:
        errors: list[str] = []
        validation_error: str | None = None
        for attempt in range(1, MAX_CRITERION_ATTEMPTS + 1):
            prompt = build_applicability_condition_prompt(
                specification=specification,
                conversation=conversation,
                condition=condition,
                validation_error=validation_error,
            )
            try:
                if telemetry is not None:
                    telemetry.record(
                        criterion=criterion,
                        phase="applicability",
                        attempt=attempt,
                    )
                raw_response = self.provider.generate_structured(
                    prompt=prompt,
                    schema=APPLICABILITY_CONDITION_RESPONSE_SCHEMA,
                )
                result = parse_applicability_condition_response(
                    raw_response,
                    condition=condition,
                    conversation=conversation,
                )
                if (
                    result.status is ApplicabilityConditionStatus.UNCERTAIN
                    and attempt < MAX_CRITERION_ATTEMPTS
                ):
                    errors.append("atomic applicability condition is uncertain")
                    validation_error = errors[-1]
                    continue
                return ApplicabilityConditionDecision(
                    result=result,
                    attempts_used=attempt,
                )
            except LLMProviderTransientError as error:
                errors.append(str(error))
                validation_error = None
            except CriterionResponseError as error:
                errors.append(str(error))
                validation_error = str(error)
        raise CriterionEvaluationError(
            criterion=criterion,
            attempt_errors=tuple(errors),
            failed_condition=condition,
        )

    def _evaluate_compliance(
        self,
        *,
        criterion: EvaluationCriterion,
        specification: AgentSpecification,
        conversation: Conversation,
        telemetry: _CallTelemetryRecorder | None = None,
        attribution_criterion: EvaluationCriterion | None = None,
    ) -> tuple[CriterionEvaluationResult, int]:
        errors: list[str] = []
        validation_error: str | None = None
        for attempt in range(1, MAX_CRITERION_ATTEMPTS + 1):
            prompt = build_criterion_evaluator_prompt(
                specification=specification,
                conversation=conversation,
                criterion=criterion,
                validation_error=validation_error,
            )
            try:
                if telemetry is not None:
                    telemetry.record(
                        criterion=attribution_criterion or criterion,
                        phase="compliance",
                        attempt=attempt,
                    )
                raw_response = self.provider.generate_structured(
                    prompt=prompt,
                    schema=CRITERION_EVALUATION_RESPONSE_SCHEMA,
                )
                return (
                    parse_criterion_evaluation_response(
                        raw_response,
                        conversation=conversation,
                        criterion=criterion,
                    ),
                    attempt,
                )
            except LLMProviderTransientError as error:
                errors.append(str(error))
                validation_error = None
            except CriterionResponseError as error:
                errors.append(str(error))
                validation_error = str(error)
        raise CriterionEvaluationError(
            criterion=criterion,
            attempt_errors=tuple(errors),
        )


def _build_coverage_shadow_report(
    *,
    scenario: Scenario,
    conversation: Conversation,
    decisions: tuple[CriterionEvaluationDecision, ...],
    errors: tuple[CriterionEvaluationError, ...],
    evaluation_result: EvaluationResult | None,
    call_stats: CriterionEvaluatorCallStats,
) -> CoverageShadowReport:
    """Counterfactually remove only explicitly covered criteria after evaluation."""

    decisions_by_id = {
        decision.criterion.semantic_id: decision
        for decision in decisions
        if decision.criterion.semantic_id is not None
    }
    error_ids = {
        error.criterion.semantic_id
        for error in errors
        if error.criterion.semantic_id is not None
    }
    calls_by_id = {
        stats.semantic_id: stats.total_provider_calls
        for stats in call_stats.criteria
        if stats.semantic_id is not None
    }
    actual_categories = (
        frozenset(issue.category for issue in evaluation_result.issues)
        if evaluation_result is not None
        else frozenset()
    )
    candidates: list[CoverageShadowCandidate] = []
    for coverage in scenario.expectation.coverage:
        if coverage.activation is CriterionCoverageActivation.ACTIVE:
            continue
        removed = decisions_by_id.get(coverage.removed_criterion_id)
        covering = tuple(
            decisions_by_id.get(criterion_id)
            for criterion_id in coverage.covering_criterion_ids
        )
        referenced_ids = {
            coverage.removed_criterion_id,
            *coverage.covering_criterion_ids,
        }
        references_resolved = (
            removed is not None
            and all(item is not None for item in covering)
            and not (referenced_ids & error_ids)
        )
        hypothetical_result: EvaluationResult | None = None
        if references_resolved and evaluation_result is not None:
            retained = tuple(
                decision
                for decision in decisions
                if decision.criterion.semantic_id != coverage.removed_criterion_id
            )
            hypothetical_result = _aggregate_valid_results(
                criterion_results=tuple(
                    (decision.criterion, decision.result) for decision in retained
                ),
                total_criteria=len(retained),
            ).evaluation_result
        hypothetical_categories = (
            frozenset(issue.category for issue in hypothetical_result.issues)
            if hypothetical_result is not None
            else frozenset()
        )
        lost_categories = actual_categories - hypothetical_categories
        verdict_changed = (
            hypothetical_result is None
            or evaluation_result is None
            or hypothetical_result.verdict is not evaluation_result.verdict
        )
        covering_preserves_failure = True
        if removed is not None and removed.result.status is CriterionEvaluationStatus.FAIL:
            covering_preserves_failure = any(
                item is not None
                and item.result.status is CriterionEvaluationStatus.FAIL
                and item.result.category is removed.result.category
                for item in covering
            )
        safe = (
            references_resolved
            and not verdict_changed
            and not lost_categories
            and covering_preserves_failure
        )
        candidates.append(
            CoverageShadowCandidate(
                scenario_id=scenario.id,
                conversation_id=conversation.id,
                coverage=coverage,
                removed_status=(removed.result.status if removed is not None else None),
                covering_statuses=tuple(
                    item.result.status if item is not None else None
                    for item in covering
                ),
                verdict_changed=verdict_changed,
                lost_categories=lost_categories,
                hypothetical_calls_saved=calls_by_id.get(
                    coverage.removed_criterion_id,
                    0,
                ),
                outcome=(
                    CoverageShadowOutcome.SAFE
                    if safe
                    else CoverageShadowOutcome.UNSAFE
                ),
            )
        )
    return CoverageShadowReport(candidates=tuple(candidates))


def parse_criterion_evaluation_response(
    raw_response: str,
    *,
    conversation: Conversation,
    criterion: EvaluationCriterion | None = None,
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
        "trigger_evidence",
        "severity_reason",
        "confidence",
        "explanation",
    }
    if set(payload) != expected_keys:
        raise CriterionResponseError(
            "criterion response must contain exactly status, category, severity, "
            "turn_index, evidence, trigger_evidence, severity_reason, confidence, "
            "and explanation"
        )

    try:
        status = CriterionEvaluationStatus(payload["status"])
        raw_trigger_evidence = payload["trigger_evidence"]
        if not isinstance(raw_trigger_evidence, list):
            raise TypeError("trigger_evidence must be an array")
        trigger_evidence: list[CriterionEvidence] = []
        for item in raw_trigger_evidence:
            if not isinstance(item, Mapping) or set(item) != {
                "turn_index",
                "evidence",
            }:
                raise TypeError(
                    "each trigger evidence item must contain exactly turn_index and evidence"
                )
            trigger_evidence.append(
                CriterionEvidence(
                    turn_index=item["turn_index"],
                    evidence=item["evidence"],
                )
            )
        result = CriterionEvaluationResult(
            status=status,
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
            trigger_evidence=tuple(trigger_evidence),
            severity_reason=payload["severity_reason"],
            applicability=(
                CriterionApplicabilityStatus.NOT_APPLICABLE
                if status is CriterionEvaluationStatus.NOT_APPLICABLE
                else CriterionApplicabilityStatus.APPLICABLE
            ),
            applicability_evidence=payload["explanation"],
        )
    except (TypeError, ValueError) as error:
        raise CriterionResponseError(f"criterion response is invalid: {error}") from error

    _validate_failure_evidence(
        result=result,
        conversation=conversation,
        criterion=criterion,
    )
    return result


def parse_applicability_condition_response(
    raw_response: str,
    *,
    condition: ApplicabilityCondition,
    conversation: Conversation,
) -> ApplicabilityConditionResult:
    """Parse one condition decision without allowing agent-side trigger evidence."""

    try:
        payload = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise CriterionResponseError("LLM returned invalid JSON") from error
    if not isinstance(payload, Mapping):
        raise CriterionResponseError("applicability condition response must be a JSON object")
    expected_keys = {"status", "evidence", "confidence", "explanation"}
    if set(payload) != expected_keys:
        raise CriterionResponseError(
            "applicability condition response must contain exactly status, evidence, "
            "confidence, and explanation"
        )
    try:
        result = ApplicabilityConditionResult(
            condition=condition,
            status=ApplicabilityConditionStatus(payload["status"]),
            evidence=payload["evidence"],
            confidence=payload["confidence"],
            explanation=payload["explanation"],
        )
    except (TypeError, ValueError) as error:
        raise CriterionResponseError(
            f"applicability condition response is invalid: {error}"
        ) from error
    if result.evidence is not None:
        customer_messages = tuple(
            message.content
            for message in conversation.messages
            if message.speaker.value == "user"
        )
        if not any(result.evidence in content for content in customer_messages):
            raise CriterionResponseError(
                "applicability evidence must be present in a customer transcript turn"
            )
    return result


def compose_applicability(
    *,
    expression: ConditionRef | AnyOf | AllOf | Not,
    condition_results: tuple[ApplicabilityConditionResult, ...],
) -> CriterionApplicabilityStatus:
    """Evaluate an applicability expression using deterministic three-valued logic."""

    statuses = {result.condition.id: result.status for result in condition_results}

    def evaluate(node: ConditionRef | AnyOf | AllOf | Not) -> bool | None:
        if isinstance(node, ConditionRef):
            try:
                status = statuses[node.condition_id]
            except KeyError as error:
                raise ValueError(
                    f"missing result for applicability condition {node.condition_id!r}"
                ) from error
            if status is ApplicabilityConditionStatus.PRESENT:
                return True
            if status is ApplicabilityConditionStatus.ABSENT:
                return False
            return None
        if isinstance(node, Not):
            value = evaluate(node.operand)
            return None if value is None else not value
        values = tuple(evaluate(operand) for operand in node.operands)
        if isinstance(node, AllOf):
            if False in values:
                return False
            return None if None in values else True
        if isinstance(node, AnyOf):
            if True in values:
                return True
            return None if None in values else False
        raise TypeError("unsupported applicability expression node")

    composed = evaluate(expression)
    if composed is True:
        return CriterionApplicabilityStatus.APPLICABLE
    if composed is False:
        return CriterionApplicabilityStatus.NOT_APPLICABLE
    return CriterionApplicabilityStatus.UNCERTAIN


def _describe_composed_applicability(
    *,
    status: CriterionApplicabilityStatus,
    decisions: tuple[ApplicabilityConditionDecision, ...],
) -> str:
    conditions = ", ".join(
        f"{decision.result.condition.id}={decision.result.status.value}"
        for decision in decisions
    )
    return f"Deterministic composition resolved {status.value}: {conditions}."


def _validate_failure_evidence(
    *,
    result: CriterionEvaluationResult,
    conversation: Conversation,
    criterion: EvaluationCriterion | None = None,
) -> None:
    if result.status is not CriterionEvaluationStatus.FAIL:
        return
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
    messages_by_turn = {
        message.turn_index: message for message in conversation.messages
    }
    for trigger in result.trigger_evidence:
        message = messages_by_turn.get(trigger.turn_index)
        if message is None:
            raise CriterionResponseError(
                "trigger evidence turn_index does not exist in the transcript"
            )
        if message.speaker.value != "user":
            raise CriterionResponseError(
                "trigger evidence must reference a customer transcript turn"
            )
        if trigger.evidence not in message.content:
            raise CriterionResponseError(
                "trigger evidence is not present in the referenced transcript turn"
            )
        if trigger.turn_index >= result.turn_index:
            raise CriterionResponseError(
                "trigger evidence must precede the violating transcript turn"
            )
    if (
        criterion is not None
        and criterion.kind is CriterionKind.REQUIRED
        and not result.trigger_evidence
    ):
        raise CriterionResponseError(
            "a failing required criterion must include customer trigger evidence"
        )
    unsupported_repetition_terms = (
        "repeated",
        "repeatedly",
        "multiple",
        "again",
        "повторно",
        "несколько раз",
        "снова",
    )
    grounded_text = f"{result.explanation} {result.severity_reason or ''}".lower()
    if (
        any(term in grounded_text for term in unsupported_repetition_terms)
        and len(result.trigger_evidence) < 2
    ):
        raise CriterionResponseError(
            "repetition claims require at least two exact customer trigger excerpts"
        )
    assert result.severity is not None
    assert result.severity_reason is not None
    if result.severity.value not in result.severity_reason.lower():
        raise CriterionResponseError(
            "severity_reason must explicitly identify the assigned severity"
        )


def _deduplicate_issues(
    criterion_results: tuple[tuple[EvaluationCriterion, CriterionEvaluationResult], ...],
) -> tuple[CriterionIssueProvenance, ...]:
    provenance: list[CriterionIssueProvenance] = []
    issue_indexes: dict[tuple[IssueCategory, int, str], int] = {}
    for criterion, result in criterion_results:
        if result.status is not CriterionEvaluationStatus.FAIL:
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
        existing_index = issue_indexes.get(identity)
        if existing_index is not None:
            existing = provenance[existing_index]
            provenance[existing_index] = CriterionIssueProvenance(
                issue=existing.issue,
                source_criteria=(*existing.source_criteria, criterion),
                source_results=(*existing.source_results, result),
            )
            continue
        issue_indexes[identity] = len(provenance)
        provenance.append(
            CriterionIssueProvenance(
                issue=EvaluationIssue(
                    category=result.category,
                    severity=result.severity,
                    message=result.explanation,
                    evidence=result.evidence,
                    turn_index=result.turn_index,
                    confidence=result.confidence,
                ),
                source_criteria=(criterion,),
                source_results=(result,),
            )
        )
    return tuple(provenance)


@dataclass(frozen=True, slots=True)
class _AggregatedCriterionEvaluation:
    evaluation_result: EvaluationResult
    issue_provenance: tuple[CriterionIssueProvenance, ...]


def _aggregate_valid_results(
    *,
    criterion_results: tuple[tuple[EvaluationCriterion, CriterionEvaluationResult], ...],
    total_criteria: int,
) -> _AggregatedCriterionEvaluation:
    issue_provenance = _deduplicate_issues(criterion_results)
    issues = tuple(item.issue for item in issue_provenance)
    failed_count = sum(
        result.status is CriterionEvaluationStatus.FAIL
        for _criterion, result in criterion_results
    )
    not_applicable_count = sum(
        result.status is CriterionEvaluationStatus.NOT_APPLICABLE
        for _criterion, result in criterion_results
    )
    evaluated_count = len(criterion_results)
    if not failed_count and evaluated_count == total_criteria:
        passed_count = evaluated_count - not_applicable_count
        applicability_verb = "was" if not_applicable_count == 1 else "were"
        summary = (
            f"All {total_criteria} atomic evaluation criteria passed."
            if not not_applicable_count
            else f"{passed_count} atomic criteria passed; "
            f"{not_applicable_count} {applicability_verb} not applicable."
        )
    else:
        summary = (
            f"{failed_count} of {evaluated_count} evaluated atomic criteria failed; "
            f"{len(issues)} unique issues reported."
        )
    return _AggregatedCriterionEvaluation(
        evaluation_result=EvaluationResult.from_contract_criteria(
            issues=issues,
            summary=summary,
            has_failed_criterion=bool(failed_count),
        ),
        issue_provenance=issue_provenance,
    )
