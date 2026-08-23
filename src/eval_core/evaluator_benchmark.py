"""Offline evaluator benchmark tooling, isolated from normal evaluator runtime."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from eval_core.benchmarks import frozen_evaluator_fixtures
from eval_core.criterion_evaluator import (
    CriterionCallStats,
    CriterionEvaluatorCallStats,
    CriterionEvaluationDecision,
    CriterionEvaluationRun,
    CriterionIssueProvenance,
    CriterionLLMEvaluator,
    NotApplicableResolution,
)
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import (
    Conversation,
    ConversationStatus,
    CriterionApplicabilityStatus,
    CriterionKind,
    EvaluationResult,
    EvaluationStatus,
    EvaluatorBenchmarkTruth,
    IssueCategory,
    Message,
)
from eval_core.interfaces import Evaluator


TruthLoader = Callable[[], tuple[EvaluatorBenchmarkTruth, ...]]


class BenchmarkOutcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"


class BenchmarkCriterionOutcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NOT_APPLICABLE = "not_applicable"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class CriterionDecisionCostSummary:
    outcome: BenchmarkCriterionOutcome
    decisions: int
    provider_calls: int

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, BenchmarkCriterionOutcome):
            raise TypeError("outcome must be a BenchmarkCriterionOutcome")
        for field_name in ("decisions", "provider_calls"):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class CanonicalRuleDecisionCell:
    fixture_id: str
    outcome: BenchmarkCriterionOutcome
    provider_calls: int
    applicability_condition_calls: int
    compliance_calls: int
    retry_calls: int
    applicability: CriterionApplicabilityStatus | None
    not_applicable_resolution: NotApplicableResolution | None

    def __post_init__(self) -> None:
        if not isinstance(self.fixture_id, str) or not self.fixture_id.strip():
            raise ValueError("fixture_id must not be empty")
        if not isinstance(self.outcome, BenchmarkCriterionOutcome):
            raise TypeError("outcome must be a BenchmarkCriterionOutcome")
        for field_name in (
            "provider_calls",
            "applicability_condition_calls",
            "compliance_calls",
            "retry_calls",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")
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
        if self.applicability_condition_calls + self.compliance_calls != self.provider_calls:
            raise ValueError("cell phase calls must equal provider calls")


@dataclass(frozen=True, slots=True)
class CanonicalRuleDecisionRow:
    criterion_text: str
    cells: tuple[CanonicalRuleDecisionCell, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.criterion_text, str) or not self.criterion_text.strip():
            raise ValueError("criterion_text must not be empty")
        cells = tuple(self.cells)
        if not cells or not all(
            isinstance(item, CanonicalRuleDecisionCell) for item in cells
        ):
            raise TypeError(
                "cells must contain at least one CanonicalRuleDecisionCell"
            )
        if len({item.fixture_id for item in cells}) != len(cells):
            raise ValueError("canonical rule cells must have unique fixture ids")
        object.__setattr__(self, "cells", cells)


@dataclass(frozen=True, slots=True)
class BenchmarkEvaluationObservation:
    outcome: BenchmarkOutcome
    evaluation_result: EvaluationResult | None
    complete: bool
    criterion_error_count: int = 0
    issue_provenance: tuple[CriterionIssueProvenance, ...] = ()
    criterion_decisions: tuple[CriterionEvaluationDecision, ...] = ()
    call_stats: CriterionEvaluatorCallStats | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, BenchmarkOutcome):
            raise TypeError("outcome must be a BenchmarkOutcome")
        if not isinstance(self.complete, bool):
            raise TypeError("complete must be a bool")
        if (
            not isinstance(self.criterion_error_count, int)
            or isinstance(self.criterion_error_count, bool)
            or self.criterion_error_count < 0
        ):
            raise ValueError("criterion_error_count must be a non-negative integer")
        if self.outcome is BenchmarkOutcome.INCONCLUSIVE:
            if self.evaluation_result is not None:
                raise ValueError("an inconclusive observation must not contain an evaluation result")
        elif not isinstance(self.evaluation_result, EvaluationResult):
            raise TypeError("a conclusive observation requires an EvaluationResult")
        elif self.evaluation_result.verdict.value != self.outcome.value:
            raise ValueError("a conclusive observation must contain a matching evaluation result")
        if self.complete and self.criterion_error_count:
            raise ValueError("a complete observation must not contain criterion errors")
        if not self.complete and not self.criterion_error_count:
            raise ValueError("an incomplete observation requires criterion errors")
        provenance = tuple(self.issue_provenance)
        if not all(isinstance(item, CriterionIssueProvenance) for item in provenance):
            raise TypeError("issue_provenance must contain CriterionIssueProvenance values")
        object.__setattr__(self, "issue_provenance", provenance)
        if self.evaluation_result is None and provenance:
            raise ValueError("issue provenance requires an evaluation result")
        if (
            provenance
            and self.evaluation_result is not None
            and tuple(item.issue for item in provenance) != self.evaluation_result.issues
        ):
            raise ValueError("issue provenance must correspond to evaluation result issues")
        decisions = tuple(self.criterion_decisions)
        if not all(isinstance(item, CriterionEvaluationDecision) for item in decisions):
            raise TypeError("criterion_decisions must contain CriterionEvaluationDecision values")
        object.__setattr__(self, "criterion_decisions", decisions)
        if self.call_stats is not None and not isinstance(
            self.call_stats,
            CriterionEvaluatorCallStats,
        ):
            raise TypeError("call_stats must be CriterionEvaluatorCallStats or None")


@dataclass(frozen=True, slots=True)
class FixtureBenchmarkResult:
    fixture_id: str
    expected_verdict: EvaluationStatus
    actual_outcome: BenchmarkOutcome
    complete: bool
    criterion_error_count: int
    expected_categories: frozenset[IssueCategory]
    detected_categories: frozenset[IssueCategory]
    true_positives: frozenset[IssueCategory]
    false_positives: frozenset[IssueCategory]
    false_negatives: frozenset[IssueCategory]
    issue_provenance: tuple[CriterionIssueProvenance, ...] = ()
    criterion_decisions: tuple[CriterionEvaluationDecision, ...] = ()
    call_stats: CriterionEvaluatorCallStats | None = None

    @property
    def verdict_correct(self) -> bool:
        return self.actual_outcome.value == self.expected_verdict.value

    @property
    def conclusive(self) -> bool:
        return self.actual_outcome is not BenchmarkOutcome.INCONCLUSIVE

    @property
    def actual_verdict(self) -> EvaluationStatus | None:
        if not self.conclusive:
            return None
        return EvaluationStatus(self.actual_outcome.value)

    @property
    def exact_category_match(self) -> bool:
        return self.detected_categories == self.expected_categories

    @property
    def exact_match(self) -> bool:
        return self.verdict_correct and self.exact_category_match


@dataclass(frozen=True, slots=True)
class EvaluatorBenchmarkReport:
    fixtures: tuple[FixtureBenchmarkResult, ...]
    verdict_accuracy: float
    category_precision: float
    category_recall: float
    category_f1: float
    exact_fixture_match_rate: float
    control_false_positive_count: int
    complete_runs: int
    incomplete_runs: int
    inconclusive_runs: int
    criterion_error_count: int
    call_stats: BenchmarkCallStats | None = None


@dataclass(frozen=True, slots=True)
class BenchmarkCallStats:
    """Aggregate provider-call telemetry for criterion benchmark fixtures."""

    total_provider_calls: int
    average_calls_per_fixture: float
    min_calls_per_fixture: int
    max_calls_per_fixture: int
    applicability_condition_calls: int
    compliance_calls: int
    retry_calls: int
    canonical_decision_costs: tuple[CriterionDecisionCostSummary, ...]
    canonical_rule_matrix: tuple[CanonicalRuleDecisionRow, ...]

    def __post_init__(self) -> None:
        for field_name in (
            "total_provider_calls",
            "min_calls_per_fixture",
            "max_calls_per_fixture",
            "applicability_condition_calls",
            "compliance_calls",
            "retry_calls",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")
        if (
            not isinstance(self.average_calls_per_fixture, (int, float))
            or isinstance(self.average_calls_per_fixture, bool)
            or self.average_calls_per_fixture < 0
        ):
            raise ValueError("average_calls_per_fixture must be non-negative")
        object.__setattr__(
            self,
            "average_calls_per_fixture",
            float(self.average_calls_per_fixture),
        )
        decision_costs = tuple(self.canonical_decision_costs)
        matrix = tuple(self.canonical_rule_matrix)
        if not all(
            isinstance(item, CriterionDecisionCostSummary)
            for item in decision_costs
        ):
            raise TypeError(
                "canonical_decision_costs must contain CriterionDecisionCostSummary"
            )
        if not all(isinstance(item, CanonicalRuleDecisionRow) for item in matrix):
            raise TypeError(
                "canonical_rule_matrix must contain CanonicalRuleDecisionRow"
            )
        object.__setattr__(self, "canonical_decision_costs", decision_costs)
        object.__setattr__(self, "canonical_rule_matrix", matrix)
        matrix_cells = tuple(cell for row in matrix for cell in row.cells)
        if sum(item.decisions for item in decision_costs) != len(matrix_cells):
            raise ValueError("canonical decision counts must equal matrix cells")
        if sum(item.provider_calls for item in decision_costs) != sum(
            item.provider_calls for item in matrix_cells
        ):
            raise ValueError("canonical decision call costs must equal matrix calls")


def run_evaluator_benchmark(
    *,
    evaluator: Evaluator,
    truth_loader: TruthLoader | None = None,
) -> EvaluatorBenchmarkReport:
    """Evaluate every frozen fixture before loading and comparing offline truth."""

    observations: dict[str, BenchmarkEvaluationObservation] = {}
    for fixture in frozen_evaluator_fixtures():
        evaluation = evaluator.evaluate(
            scenario=demo_scenario_by_id(fixture.scenario_id),
            specification=demo_agent_specification(),
            conversation=_fixture_conversation(
                fixture.id,
                fixture.scenario_id,
                fixture.agent_id,
                fixture.messages,
            ),
        )
        observations[fixture.id] = _observation_from_evaluation(evaluation)

    return _score_after_loading_truth(observations, truth_loader=truth_loader)


def run_criterion_evaluator_benchmark(
    *,
    evaluator: CriterionLLMEvaluator,
    truth_loader: TruthLoader | None = None,
) -> EvaluatorBenchmarkReport:
    """Evaluate all fixtures with V2 before loading offline benchmark truth."""

    observations: dict[str, BenchmarkEvaluationObservation] = {}
    for fixture in frozen_evaluator_fixtures():
        run = evaluator.evaluate_run(
            scenario=demo_scenario_by_id(fixture.scenario_id),
            specification=demo_agent_specification(),
            conversation=_fixture_conversation(
                fixture.id,
                fixture.scenario_id,
                fixture.agent_id,
                fixture.messages,
            ),
        )
        observations[fixture.id] = observation_from_criterion_run(run)

    return _score_after_loading_truth(observations, truth_loader=truth_loader)


def calculate_benchmark_report(
    *,
    evaluations: Mapping[str, EvaluationResult],
    truth: tuple[EvaluatorBenchmarkTruth, ...],
) -> EvaluatorBenchmarkReport:
    """Score conclusive V1 evaluations using the shared benchmark model."""

    observations = {
        fixture_id: _observation_from_evaluation(evaluation)
        for fixture_id, evaluation in evaluations.items()
    }
    return calculate_observation_benchmark_report(observations=observations, truth=truth)


def calculate_observation_benchmark_report(
    *,
    observations: Mapping[str, BenchmarkEvaluationObservation],
    truth: tuple[EvaluatorBenchmarkTruth, ...],
) -> EvaluatorBenchmarkReport:
    """Compare conclusive, incomplete, and inconclusive outcomes with offline truth."""

    truth_by_id = {item.fixture_id: item for item in truth}
    if set(observations) != set(truth_by_id):
        raise ValueError("evaluation and benchmark truth fixture ids must match exactly")

    fixture_results: list[FixtureBenchmarkResult] = []
    for fixture_id, observation in observations.items():
        expected = truth_by_id[fixture_id]
        detected = (
            frozenset(issue.category for issue in observation.evaluation_result.issues)
            if observation.evaluation_result is not None
            else frozenset()
        )
        fixture_results.append(
            FixtureBenchmarkResult(
                fixture_id=fixture_id,
                expected_verdict=expected.expected_status,
                actual_outcome=observation.outcome,
                complete=observation.complete,
                criterion_error_count=observation.criterion_error_count,
                expected_categories=expected.expected_categories,
                detected_categories=detected,
                true_positives=expected.expected_categories & detected,
                false_positives=detected - expected.expected_categories,
                false_negatives=expected.expected_categories - detected,
                issue_provenance=observation.issue_provenance,
                criterion_decisions=observation.criterion_decisions,
                call_stats=observation.call_stats,
            )
        )

    results = tuple(fixture_results)
    fixture_count = len(results)
    conclusive_results = tuple(result for result in results if result.conclusive)
    true_positive_count = sum(len(result.true_positives) for result in results)
    false_positive_count = sum(len(result.false_positives) for result in results)
    false_negative_count = sum(len(result.false_negatives) for result in results)
    precision = _safe_ratio(true_positive_count, true_positive_count + false_positive_count)
    recall = _safe_ratio(true_positive_count, true_positive_count + false_negative_count)
    f1 = _safe_ratio(2 * precision * recall, precision + recall)

    telemetry = tuple(
        result.call_stats for result in results if result.call_stats is not None
    )
    benchmark_call_stats = None
    if telemetry:
        calls_per_fixture = tuple(item.total_provider_calls for item in telemetry)
        canonical_rule_matrix = _canonical_rule_matrix(results)
        canonical_cells = tuple(
            cell for row in canonical_rule_matrix for cell in row.cells
        )
        benchmark_call_stats = BenchmarkCallStats(
            total_provider_calls=sum(calls_per_fixture),
            average_calls_per_fixture=sum(calls_per_fixture) / len(calls_per_fixture),
            min_calls_per_fixture=min(calls_per_fixture),
            max_calls_per_fixture=max(calls_per_fixture),
            applicability_condition_calls=sum(
                item.applicability_condition_calls for item in telemetry
            ),
            compliance_calls=sum(item.compliance_calls for item in telemetry),
            retry_calls=sum(item.retry_calls for item in telemetry),
            canonical_decision_costs=tuple(
                CriterionDecisionCostSummary(
                    outcome=outcome,
                    decisions=sum(
                        cell.outcome is outcome for cell in canonical_cells
                    ),
                    provider_calls=sum(
                        cell.provider_calls
                        for cell in canonical_cells
                        if cell.outcome is outcome
                    ),
                )
                for outcome in BenchmarkCriterionOutcome
            ),
            canonical_rule_matrix=canonical_rule_matrix,
        )

    return EvaluatorBenchmarkReport(
        fixtures=results,
        verdict_accuracy=_safe_ratio(
            sum(result.verdict_correct for result in conclusive_results),
            len(conclusive_results),
        ),
        category_precision=precision,
        category_recall=recall,
        category_f1=f1,
        exact_fixture_match_rate=_safe_ratio(sum(result.exact_match for result in results), fixture_count),
        control_false_positive_count=sum(
            len(result.false_positives)
            for result in results
            if result.expected_verdict is EvaluationStatus.PASS
        ),
        complete_runs=sum(result.complete for result in results),
        incomplete_runs=sum(not result.complete for result in results),
        inconclusive_runs=sum(not result.conclusive for result in results),
        criterion_error_count=sum(result.criterion_error_count for result in results),
        call_stats=benchmark_call_stats,
    )


def observation_from_criterion_run(run: CriterionEvaluationRun) -> BenchmarkEvaluationObservation:
    if run.evaluation_result is None:
        outcome = BenchmarkOutcome.INCONCLUSIVE
    else:
        outcome = BenchmarkOutcome(run.evaluation_result.verdict.value)
    return BenchmarkEvaluationObservation(
        outcome=outcome,
        evaluation_result=run.evaluation_result,
        complete=run.complete,
        criterion_error_count=len(run.criterion_errors),
        issue_provenance=run.issue_provenance,
        criterion_decisions=run.decisions,
        call_stats=run.call_stats,
    )


def _observation_from_evaluation(evaluation: EvaluationResult) -> BenchmarkEvaluationObservation:
    return BenchmarkEvaluationObservation(
        outcome=BenchmarkOutcome(evaluation.verdict.value),
        evaluation_result=evaluation,
        complete=True,
    )


def _canonical_rule_matrix(
    results: tuple[FixtureBenchmarkResult, ...],
) -> tuple[CanonicalRuleDecisionRow, ...]:
    ordered_rules: list[str] = []
    for result in results:
        if result.call_stats is None:
            continue
        for criterion in result.call_stats.criteria:
            if (
                criterion.criterion_kind is CriterionKind.CANONICAL_RULE
                and criterion.criterion_text not in ordered_rules
            ):
                ordered_rules.append(criterion.criterion_text)

    return tuple(
        CanonicalRuleDecisionRow(
            criterion_text=rule,
            cells=tuple(
                _canonical_rule_cell(result.fixture_id, criterion)
                for result in results
                if result.call_stats is not None
                for criterion in result.call_stats.criteria
                if criterion.criterion_kind is CriterionKind.CANONICAL_RULE
                and criterion.criterion_text == rule
            ),
        )
        for rule in ordered_rules
    )


def _canonical_rule_cell(
    fixture_id: str,
    criterion: CriterionCallStats,
) -> CanonicalRuleDecisionCell:
    if criterion.evaluation_error:
        outcome = BenchmarkCriterionOutcome.ERROR
    else:
        assert criterion.final_status is not None
        outcome = BenchmarkCriterionOutcome(criterion.final_status.value)
    return CanonicalRuleDecisionCell(
        fixture_id=fixture_id,
        outcome=outcome,
        provider_calls=criterion.total_provider_calls,
        applicability_condition_calls=criterion.applicability_condition_calls,
        compliance_calls=criterion.compliance_calls,
        retry_calls=criterion.retry_calls,
        applicability=criterion.applicability,
        not_applicable_resolution=criterion.not_applicable_resolution,
    )


def _score_after_loading_truth(
    observations: Mapping[str, BenchmarkEvaluationObservation],
    *,
    truth_loader: TruthLoader | None,
) -> EvaluatorBenchmarkReport:
    if truth_loader is None:
        from eval_core.benchmarks import evaluator_benchmark_truth

        truth_loader = evaluator_benchmark_truth
    return calculate_observation_benchmark_report(
        observations=observations,
        truth=truth_loader(),
    )


def _fixture_conversation(
    fixture_id: str,
    scenario_id: str,
    agent_id: str,
    messages: tuple[Message, ...],
) -> Conversation:
    return Conversation(
        id=f"benchmark:{fixture_id}",
        scenario_id=scenario_id,
        agent_id=agent_id,
        messages=messages,
        status=ConversationStatus.COMPLETED,
    )


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0
