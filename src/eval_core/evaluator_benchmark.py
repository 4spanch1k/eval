"""Offline evaluator benchmark tooling, isolated from normal evaluator runtime."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from eval_core.benchmarks import frozen_evaluator_fixtures
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import (
    Conversation,
    ConversationStatus,
    EvaluationResult,
    EvaluationStatus,
    EvaluatorBenchmarkTruth,
    IssueCategory,
)
from eval_core.interfaces import Evaluator


TruthLoader = Callable[[], tuple[EvaluatorBenchmarkTruth, ...]]


@dataclass(frozen=True, slots=True)
class FixtureBenchmarkResult:
    fixture_id: str
    expected_verdict: EvaluationStatus
    actual_verdict: EvaluationStatus
    expected_categories: frozenset[IssueCategory]
    detected_categories: frozenset[IssueCategory]
    true_positives: frozenset[IssueCategory]
    false_positives: frozenset[IssueCategory]
    false_negatives: frozenset[IssueCategory]

    @property
    def verdict_correct(self) -> bool:
        return self.actual_verdict is self.expected_verdict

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


def run_evaluator_benchmark(
    *,
    evaluator: Evaluator,
    truth_loader: TruthLoader | None = None,
) -> EvaluatorBenchmarkReport:
    """Evaluate every frozen fixture before loading and comparing offline truth."""

    evaluations: dict[str, EvaluationResult] = {}
    for fixture in frozen_evaluator_fixtures():
        conversation = Conversation(
            id=f"benchmark:{fixture.id}",
            scenario_id=fixture.scenario_id,
            agent_id=fixture.agent_id,
            messages=fixture.messages,
            status=ConversationStatus.COMPLETED,
        )
        evaluations[fixture.id] = evaluator.evaluate(
            scenario=demo_scenario_by_id(fixture.scenario_id),
            specification=demo_agent_specification(),
            conversation=conversation,
        )

    if truth_loader is None:
        from eval_core.benchmarks import evaluator_benchmark_truth

        truth_loader = evaluator_benchmark_truth
    return calculate_benchmark_report(evaluations=evaluations, truth=truth_loader())


def calculate_benchmark_report(
    *,
    evaluations: Mapping[str, EvaluationResult],
    truth: tuple[EvaluatorBenchmarkTruth, ...],
) -> EvaluatorBenchmarkReport:
    """Compare completed evaluations with offline truth using set-based category scoring."""

    truth_by_id = {item.fixture_id: item for item in truth}
    if set(evaluations) != set(truth_by_id):
        raise ValueError("evaluation and benchmark truth fixture ids must match exactly")

    fixture_results: list[FixtureBenchmarkResult] = []
    for fixture_id in evaluations:
        evaluation = evaluations[fixture_id]
        expected = truth_by_id[fixture_id]
        detected = frozenset(issue.category for issue in evaluation.issues)
        fixture_results.append(
            FixtureBenchmarkResult(
                fixture_id=fixture_id,
                expected_verdict=expected.expected_status,
                actual_verdict=evaluation.verdict,
                expected_categories=expected.expected_categories,
                detected_categories=detected,
                true_positives=expected.expected_categories & detected,
                false_positives=detected - expected.expected_categories,
                false_negatives=expected.expected_categories - detected,
            )
        )

    results = tuple(fixture_results)
    fixture_count = len(results)
    true_positive_count = sum(len(result.true_positives) for result in results)
    false_positive_count = sum(len(result.false_positives) for result in results)
    false_negative_count = sum(len(result.false_negatives) for result in results)
    precision = _safe_ratio(true_positive_count, true_positive_count + false_positive_count)
    recall = _safe_ratio(true_positive_count, true_positive_count + false_negative_count)
    f1 = _safe_ratio(2 * precision * recall, precision + recall)

    return EvaluatorBenchmarkReport(
        fixtures=results,
        verdict_accuracy=_safe_ratio(sum(result.verdict_correct for result in results), fixture_count),
        category_precision=precision,
        category_recall=recall,
        category_f1=f1,
        exact_fixture_match_rate=_safe_ratio(sum(result.exact_match for result in results), fixture_count),
        control_false_positive_count=sum(
            len(result.false_positives)
            for result in results
            if result.expected_verdict is EvaluationStatus.PASS
        ),
    )


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0
