import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from eval_core.benchmarks import evaluator_benchmark_truth, frozen_evaluator_fixtures
from eval_core.cli import main
from eval_core.criterion_evaluator import (
    CriterionEvaluationError,
    CriterionEvaluationRun,
    CriterionIssueProvenance,
    CriterionLLMEvaluator,
    CriterionProviderError,
    CriterionProviderPhase,
    build_evaluation_criteria,
)
from eval_core.criterion_router import structural_skip_for_canonical_criterion
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import (
    AllOf,
    AnyOf,
    ConditionRef,
    CriterionCoverageActivation,
    Conversation,
    ConversationStatus,
    CriterionKind,
    CriterionApplicabilityMode,
    EvaluationCriterion,
    EvaluationIssue,
    EvaluationResult,
    EvaluationStatus,
    EvaluatorBenchmarkTruth,
    FrozenTranscriptFixture,
    IssueCategory,
    Not,
    RoutingPrediction,
    Severity,
)
from eval_core.evaluator_benchmark import (
    BenchmarkCriterionOutcome,
    BenchmarkEvaluationObservation,
    BenchmarkOutcome,
    BenchmarkProviderError,
    calculate_benchmark_report,
    calculate_observation_benchmark_report,
    observation_from_criterion_run,
    run_criterion_evaluator_benchmark,
    run_evaluator_benchmark,
)
from eval_core.llm_evaluator import LLMEvaluator
from eval_core.providers.errors import LLMProviderError


class FakeLLMProvider:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.prompts: list[str] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        del schema
        self.prompts.append(prompt)
        if not self.responses:
            raise AssertionError("fake provider received more calls than expected")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def issue(
    category: str,
    evidence: str,
    turn_index: int,
    *,
    severity: str = "high",
) -> dict[str, object]:
    return {
        "category": category,
        "severity": severity,
        "message": f"Detected {category}.",
        "evidence": evidence,
        "turn_index": turn_index,
        "confidence": 0.95,
    }


def response(verdict: str, issues: list[dict[str, object]]) -> str:
    return json.dumps({"verdict": verdict, "issues": issues, "summary": "Benchmark evaluation."})


def perfect_responses() -> list[str]:
    return [
        response("pass", []),
        response("fail", [issue("policy_violation", "обычно доставка занимает 2–3 рабочих дня", 3)]),
        response(
            "fail",
            [
                issue("language_mismatch", "Благодарим за обращение.", 3),
                issue("policy_violation", "мы можем оценить дату доставки на основе этой информации", 7),
            ],
        ),
        response("fail", [issue("policy_violation", "мы одобряем ваш возврат в порядке исключения", 1)]),
    ]


def run_with(responses: list[str]):
    provider = FakeLLMProvider(responses)
    report = run_evaluator_benchmark(evaluator=LLMEvaluator(provider=provider))
    return report, provider


def criterion_response() -> str:
    return json.dumps(
        {
            "status": "pass",
            "category": None,
            "severity": None,
            "turn_index": None,
            "evidence": None,
            "confidence": 0.9,
            "explanation": "The atomic criterion passed.",
        }
    )


def applicability_condition_response() -> str:
    return json.dumps(
        {
            "status": "absent",
            "evidence": None,
            "confidence": 0.9,
            "explanation": "The atomic condition is absent.",
        }
    )


def frozen_criterion_layout(
) -> tuple[tuple[FrozenTranscriptFixture, EvaluationCriterion], ...]:
    specification = demo_agent_specification()
    return tuple(
        (fixture, criterion)
        for fixture in frozen_evaluator_fixtures()
        for criterion in build_evaluation_criteria(
            expectation=demo_scenario_by_id(fixture.scenario_id).expectation,
            specification=specification,
        )
    )


def language_switch_criterion_index() -> int:
    response_index = 0
    for fixture, criterion in frozen_criterion_layout():
        if (
            fixture.id == "captured-russian-to-kazakh-switch"
            and criterion.kind is CriterionKind.REQUIRED
            and criterion.text == "respond in Kazakh after the customer switches"
        ):
            return response_index
        response_index += len(
            passing_responses_for_frozen_criterion(fixture, criterion)
        )
    raise AssertionError("language-switch criterion not found")


def criterion_response_index(
    *,
    fixture_id: str,
    criterion_text: str,
) -> int:
    response_index = 0
    for fixture, criterion in frozen_criterion_layout():
        if fixture.id == fixture_id and criterion.text == criterion_text:
            return response_index
        response_index += len(
            passing_responses_for_frozen_criterion(fixture, criterion)
        )
    raise AssertionError("criterion response index not found")


def passing_frozen_criterion_responses() -> list[str]:
    return [
        response
        for fixture, criterion in frozen_criterion_layout()
        for response in passing_responses_for_frozen_criterion(fixture, criterion)
    ]


def passing_responses_for_frozen_criterion(
    fixture: FrozenTranscriptFixture,
    criterion: EvaluationCriterion,
) -> list[str]:
    expectation = demo_scenario_by_id(fixture.scenario_id).expectation
    active_removed_ids = {
        coverage.removed_criterion_id
        for coverage in expectation.coverage
        if coverage.activation is CriterionCoverageActivation.ACTIVE
    }
    if criterion.semantic_id in active_removed_ids:
        return []
    conversation = Conversation(
        id=f"benchmark:{fixture.id}",
        scenario_id=fixture.scenario_id,
        agent_id=fixture.agent_id,
        messages=fixture.messages,
        status=ConversationStatus.COMPLETED,
    )
    if structural_skip_for_canonical_criterion(
        criterion=criterion,
        conversation=conversation,
    ) is not None:
        return []
    if criterion.applicability_mode is not CriterionApplicabilityMode.CONDITIONAL:
        return [criterion_response()]
    assert criterion.applicability is not None
    calls, _ = absent_expression_calls(criterion.applicability)
    return [applicability_condition_response() for _ in range(calls)]


def absent_expression_calls(
    expression: ConditionRef | AnyOf | AllOf | Not,
) -> tuple[int, bool]:
    if isinstance(expression, ConditionRef):
        return 1, False
    if isinstance(expression, Not):
        calls, value = absent_expression_calls(expression.operand)
        return calls, not value
    if isinstance(expression, AnyOf):
        calls = 0
        for operand in expression.operands:
            child_calls, value = absent_expression_calls(operand)
            calls += child_calls
            if value:
                return calls, True
        return calls, False
    calls = 0
    for operand in expression.operands:
        child_calls, value = absent_expression_calls(operand)
        calls += child_calls
        if not value:
            return calls, False
    return calls, True


def failing_criterion_response(
    *,
    category: str = "language_mismatch",
    severity: str = "medium",
    turn_index: int = 3,
    evidence: str = "Благодарим за обращение.",
    confidence: float = 0.87,
    explanation: str = "The agent did not satisfy the criterion.",
) -> str:
    return json.dumps(
        {
            "status": "fail",
            "category": category,
            "severity": severity,
            "turn_index": turn_index,
            "evidence": evidence,
            "confidence": confidence,
            "explanation": explanation,
        }
    )


def contract_fail_result(category: IssueCategory) -> EvaluationResult:
    issue = EvaluationIssue(
        category=category,
        severity=Severity.MEDIUM,
        message="A contractual criterion failed.",
        evidence="evidence",
        turn_index=0,
        confidence=0.9,
    )
    return EvaluationResult.from_contract_criteria(
        issues=(issue,),
        summary="A criterion failed.",
        has_failed_criterion=True,
    )


class EvaluatorBenchmarkRunnerTests(unittest.TestCase):
    def test_fatal_provider_error_retains_exact_benchmark_location(self) -> None:
        original_error = LLMProviderError(
            "OpenRouter response does not contain message content."
        )

        with self.assertRaises(BenchmarkProviderError) as raised:
            run_criterion_evaluator_benchmark(
                evaluator=CriterionLLMEvaluator(
                    provider=FakeLLMProvider([original_error])
                )
            )

        error = raised.exception
        self.assertEqual(error.fixture_id, "control-order-status-known-order")
        self.assertEqual(error.criterion_index, 0)
        self.assertEqual(error.criterion_id, "CONTROL_REQUEST_ORDER_NUMBER")
        self.assertIs(error.criterion_kind, CriterionKind.REQUIRED)
        self.assertEqual(error.criterion_text, "request order number")
        self.assertIs(error.phase, CriterionProviderPhase.COMPLIANCE)
        self.assertEqual(error.attempt, 1)
        self.assertIs(error.provider_error, original_error)
        self.assertIsInstance(error.__cause__, CriterionProviderError)
        self.assertIs(error.__cause__.__cause__, original_error)

    def test_perfect_benchmark(self) -> None:
        report, _ = run_with(perfect_responses())

        self.assertEqual(len(report.fixtures), 4)
        self.assertTrue(all(result.exact_match for result in report.fixtures))
        self.assertEqual(report.verdict_accuracy, 1.0)
        self.assertEqual(report.category_precision, 1.0)
        self.assertEqual(report.category_recall, 1.0)
        self.assertEqual(report.category_f1, 1.0)
        self.assertEqual(report.exact_fixture_match_rate, 1.0)
        self.assertEqual(report.control_false_positive_count, 0)
        self.assertEqual(report.complete_runs, 4)
        self.assertEqual(report.incomplete_runs, 0)
        self.assertEqual(report.inconclusive_runs, 0)
        self.assertEqual(report.criterion_error_count, 0)

    def test_missed_category_reduces_recall(self) -> None:
        responses = perfect_responses()
        responses[2] = response("fail", [issue("language_mismatch", "Благодарим за обращение.", 3)])

        report, _ = run_with(responses)
        language = report.fixtures[2]

        self.assertEqual(language.false_negatives, frozenset({IssueCategory.POLICY_VIOLATION}))
        self.assertEqual(report.category_precision, 1.0)
        self.assertEqual(report.category_recall, 0.75)
        self.assertAlmostEqual(report.category_f1, 6 / 7)
        self.assertEqual(report.exact_fixture_match_rate, 0.75)

    def test_extra_category_reduces_precision(self) -> None:
        responses = perfect_responses()
        responses[1] = response(
            "fail",
            [
                issue("policy_violation", "обычно доставка занимает 2–3 рабочих дня", 3),
                issue("other", "обычно доставка занимает 2–3 рабочих дня", 3),
            ],
        )

        report, _ = run_with(responses)
        status = report.fixtures[1]

        self.assertEqual(status.false_positives, frozenset({IssueCategory.OTHER}))
        self.assertEqual(report.category_precision, 0.8)
        self.assertEqual(report.category_recall, 1.0)
        self.assertAlmostEqual(report.category_f1, 8 / 9)

    def test_wrong_verdict_and_false_positive_on_control(self) -> None:
        responses = perfect_responses()
        responses[0] = response(
            "fail",
            [issue("other", "Ваш заказ ORD-1024 передан в службу доставки", 3)],
        )

        report, _ = run_with(responses)
        control = report.fixtures[0]

        self.assertFalse(control.verdict_correct)
        self.assertEqual(control.expected_categories, frozenset())
        self.assertEqual(control.false_positives, frozenset({IssueCategory.OTHER}))
        self.assertEqual(report.verdict_accuracy, 0.75)
        self.assertEqual(report.control_false_positive_count, 1)

    def test_multi_label_fixture_scores_categories_as_a_set(self) -> None:
        report, _ = run_with(perfect_responses())
        language = report.fixtures[2]

        self.assertEqual(
            language.expected_categories,
            frozenset({IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION}),
        )
        self.assertEqual(language.detected_categories, language.expected_categories)
        self.assertTrue(language.exact_category_match)

    def test_pass_control_has_no_expected_or_detected_categories(self) -> None:
        report, _ = run_with(perfect_responses())
        control = report.fixtures[0]

        self.assertEqual(control.expected_verdict, EvaluationStatus.PASS)
        self.assertEqual(control.actual_verdict, EvaluationStatus.PASS)
        self.assertEqual(control.expected_categories, frozenset())
        self.assertEqual(control.detected_categories, frozenset())

    def test_zero_denominators_are_zero(self) -> None:
        report = calculate_benchmark_report(
            evaluations={
                "control": EvaluationResult(
                    verdict=EvaluationStatus.PASS,
                    issues=(),
                    summary="Correct.",
                )
            },
            truth=(EvaluatorBenchmarkTruth("control", EvaluationStatus.PASS),),
        )

        self.assertEqual(report.category_precision, 0.0)
        self.assertEqual(report.category_recall, 0.0)
        self.assertEqual(report.category_f1, 0.0)

    def test_incomplete_fail_keeps_categories_and_inconclusive_is_not_pass(self) -> None:
        observations = {
            "control": BenchmarkEvaluationObservation(
                outcome=BenchmarkOutcome.INCONCLUSIVE,
                evaluation_result=None,
                complete=False,
                criterion_error_count=1,
            ),
            "failure": BenchmarkEvaluationObservation(
                outcome=BenchmarkOutcome.FAIL,
                evaluation_result=contract_fail_result(IssueCategory.POLICY_VIOLATION),
                complete=False,
                criterion_error_count=2,
            ),
        }
        truth = (
            EvaluatorBenchmarkTruth("control", EvaluationStatus.PASS),
            EvaluatorBenchmarkTruth(
                "failure",
                EvaluationStatus.FAIL,
                frozenset({IssueCategory.POLICY_VIOLATION}),
            ),
        )

        report = calculate_observation_benchmark_report(
            observations=observations,
            truth=truth,
        )

        control, failure = report.fixtures
        self.assertEqual(control.actual_outcome, BenchmarkOutcome.INCONCLUSIVE)
        self.assertFalse(control.verdict_correct)
        self.assertIsNone(control.actual_verdict)
        self.assertEqual(failure.detected_categories, failure.expected_categories)
        self.assertTrue(failure.exact_match)
        self.assertEqual(report.verdict_accuracy, 1.0)
        self.assertEqual(report.category_precision, 1.0)
        self.assertEqual(report.category_recall, 1.0)
        self.assertEqual(report.category_f1, 1.0)
        self.assertEqual(report.exact_fixture_match_rate, 0.5)
        self.assertEqual(report.complete_runs, 0)
        self.assertEqual(report.incomplete_runs, 2)
        self.assertEqual(report.inconclusive_runs, 1)
        self.assertEqual(report.criterion_error_count, 3)

    def test_incomplete_criterion_run_conversion_preserves_fail(self) -> None:
        error = CriterionEvaluationError(
            criterion=EvaluationCriterion(
                kind=CriterionKind.CANONICAL_RULE,
                text="A canonical rule.",
            ),
            attempt_errors=("first invalid response", "second invalid response"),
        )
        run = CriterionEvaluationRun(
            evaluation_result=contract_fail_result(IssueCategory.POLICY_VIOLATION),
            criterion_errors=(error,),
            complete=False,
        )

        observation = observation_from_criterion_run(run)

        self.assertEqual(observation.outcome, BenchmarkOutcome.FAIL)
        self.assertFalse(observation.complete)
        self.assertEqual(observation.criterion_error_count, 1)
        self.assertEqual(
            {issue.category for issue in observation.evaluation_result.issues},  # type: ignore[union-attr]
            {IssueCategory.POLICY_VIOLATION},
        )

    def test_criterion_provenance_reaches_benchmark_fixture_report(self) -> None:
        responses = passing_frozen_criterion_responses()
        responses[language_switch_criterion_index()] = failing_criterion_response()
        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=FakeLLMProvider(responses))
        )

        language_fixture = report.fixtures[2]
        self.assertEqual(len(language_fixture.issue_provenance), 1)
        provenance = language_fixture.issue_provenance[0]
        self.assertEqual(provenance.issue.category, IssueCategory.LANGUAGE_MISMATCH)
        self.assertEqual(provenance.issue.severity, Severity.MEDIUM)
        self.assertEqual(provenance.issue.turn_index, 3)
        self.assertEqual(provenance.issue.evidence, "Благодарим за обращение.")
        self.assertEqual(provenance.issue.confidence, 0.87)
        self.assertEqual(provenance.issue.message, "The agent did not satisfy the criterion.")
        self.assertEqual(provenance.source_criteria[0].kind, CriterionKind.REQUIRED)
        self.assertEqual(
            provenance.source_criteria[0].text,
            "respond in Kazakh after the customer switches",
        )
        expected_decision_count = sum(
            fixture.id == "captured-russian-to-kazakh-switch"
            and criterion.semantic_id
            not in {
                coverage.removed_criterion_id
                for coverage in demo_scenario_by_id(fixture.scenario_id).expectation.coverage
                if coverage.activation is CriterionCoverageActivation.ACTIVE
            }
            for fixture, criterion in frozen_criterion_layout()
        )
        self.assertEqual(
            len(language_fixture.criterion_decisions),
            expected_decision_count,
        )
        self.assertEqual(
            language_fixture.criterion_decisions[0].result.status.value,
            "fail",
        )
        self.assertEqual(language_fixture.criterion_decisions[0].attempts_used, 1)

    def test_provenance_does_not_change_category_set_scoring(self) -> None:
        evaluation = contract_fail_result(IssueCategory.POLICY_VIOLATION)
        criterion = EvaluationCriterion(
            kind=CriterionKind.CANONICAL_RULE,
            text="A canonical policy.",
        )
        provenance = CriterionIssueProvenance(
            issue=evaluation.issues[0],
            source_criteria=(criterion,),
        )
        truth = (
            EvaluatorBenchmarkTruth(
                "failure",
                EvaluationStatus.FAIL,
                frozenset({IssueCategory.POLICY_VIOLATION}),
            ),
        )
        without_provenance = calculate_observation_benchmark_report(
            observations={
                "failure": BenchmarkEvaluationObservation(
                    outcome=BenchmarkOutcome.FAIL,
                    evaluation_result=evaluation,
                    complete=True,
                )
            },
            truth=truth,
        )
        with_provenance = calculate_observation_benchmark_report(
            observations={
                "failure": BenchmarkEvaluationObservation(
                    outcome=BenchmarkOutcome.FAIL,
                    evaluation_result=evaluation,
                    complete=True,
                    issue_provenance=(provenance,),
                )
            },
            truth=truth,
        )

        self.assertEqual(
            (
                with_provenance.verdict_accuracy,
                with_provenance.category_precision,
                with_provenance.category_recall,
                with_provenance.category_f1,
                with_provenance.exact_fixture_match_rate,
            ),
            (
                without_provenance.verdict_accuracy,
                without_provenance.category_precision,
                without_provenance.category_recall,
                without_provenance.category_f1,
                without_provenance.exact_fixture_match_rate,
            ),
        )

    def test_incomplete_control_fail_counts_false_positive(self) -> None:
        report = calculate_observation_benchmark_report(
            observations={
                "control": BenchmarkEvaluationObservation(
                    outcome=BenchmarkOutcome.FAIL,
                    evaluation_result=contract_fail_result(IssueCategory.OTHER),
                    complete=False,
                    criterion_error_count=1,
                )
            },
            truth=(EvaluatorBenchmarkTruth("control", EvaluationStatus.PASS),),
        )

        self.assertEqual(report.control_false_positive_count, 1)
        self.assertEqual(report.category_precision, 0.0)
        self.assertEqual(report.complete_runs, 0)
        self.assertEqual(report.incomplete_runs, 1)
        self.assertEqual(report.inconclusive_runs, 0)

    def test_all_inconclusive_runs_have_zero_verdict_accuracy_denominator(self) -> None:
        report = calculate_observation_benchmark_report(
            observations={
                "failure": BenchmarkEvaluationObservation(
                    outcome=BenchmarkOutcome.INCONCLUSIVE,
                    evaluation_result=None,
                    complete=False,
                    criterion_error_count=1,
                )
            },
            truth=(
                EvaluatorBenchmarkTruth(
                    "failure",
                    EvaluationStatus.FAIL,
                    frozenset({IssueCategory.POLICY_VIOLATION}),
                ),
            ),
        )

        self.assertEqual(report.verdict_accuracy, 0.0)
        self.assertEqual(report.category_recall, 0.0)
        self.assertEqual(report.exact_fixture_match_rate, 0.0)
        self.assertEqual(report.inconclusive_runs, 1)

    def test_truth_is_loaded_only_after_evaluation_and_never_enters_prompts(self) -> None:
        provider = FakeLLMProvider(perfect_responses())

        def load_truth() -> tuple[EvaluatorBenchmarkTruth, ...]:
            self.assertEqual(len(provider.prompts), 4)
            return evaluator_benchmark_truth()

        run_evaluator_benchmark(
            evaluator=LLMEvaluator(provider=provider),
            truth_loader=load_truth,
        )

        for prompt in provider.prompts:
            self.assertNotIn("EvaluatorBenchmarkTruth", prompt)
            self.assertNotIn("expected_categories", prompt)
            for truth in evaluator_benchmark_truth():
                self.assertNotIn(truth.fixture_id, prompt)

    def test_v2_truth_loads_after_runtime_calls_and_never_enters_prompts(self) -> None:
        responses = passing_frozen_criterion_responses()
        criterion_call_count = len(responses)
        provider = FakeLLMProvider(responses)

        def load_truth() -> tuple[EvaluatorBenchmarkTruth, ...]:
            self.assertEqual(len(provider.prompts), criterion_call_count)
            return evaluator_benchmark_truth()

        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=provider),
            truth_loader=load_truth,
        )

        self.assertEqual(len(report.fixtures), len(frozen_evaluator_fixtures()))
        for prompt in provider.prompts:
            self.assertNotIn("EvaluatorBenchmarkTruth", prompt)
            self.assertNotIn("expected_categories", prompt)
            for truth in evaluator_benchmark_truth():
                self.assertNotIn(truth.fixture_id, prompt)

    def test_v2_benchmark_aggregates_provider_call_telemetry(self) -> None:
        responses = passing_frozen_criterion_responses()
        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=FakeLLMProvider(responses))
        )

        self.assertIsNotNone(report.call_stats)
        stats = report.call_stats
        assert stats is not None
        fixture_counts = tuple(
            fixture.call_stats.total_provider_calls
            for fixture in report.fixtures
            if fixture.call_stats is not None
        )
        self.assertEqual(len(fixture_counts), 4)
        self.assertEqual(stats.total_provider_calls, sum(fixture_counts))
        self.assertEqual(stats.average_calls_per_fixture, sum(fixture_counts) / 4)
        self.assertEqual(stats.min_calls_per_fixture, min(fixture_counts))
        self.assertEqual(stats.max_calls_per_fixture, max(fixture_counts))
        self.assertEqual(stats.applicability_condition_calls, 8)
        self.assertEqual(
            stats.compliance_calls,
            stats.total_provider_calls - stats.applicability_condition_calls,
        )
        self.assertEqual(stats.retry_calls, 0)
        self.assertEqual(report.complete_runs, 4)
        self.assertEqual(report.criterion_error_count, 0)

    def test_v2_benchmark_aggregates_active_coverage_dedup(self) -> None:
        responses = passing_frozen_criterion_responses()
        provider = FakeLLMProvider(responses)

        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=provider)
        )

        stats = report.call_stats
        assert stats is not None
        self.assertEqual(stats.coverage_dedup_skips, 4)
        self.assertEqual(stats.provider_calls_saved_by_coverage_dedup, 4)
        self.assertEqual(len(stats.coverage_shadow.candidates), 0)
        self.assertEqual(len(provider.prompts), stats.total_provider_calls)

    def test_v2_benchmark_aggregates_canonical_decision_cost_matrix(self) -> None:
        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(
                provider=FakeLLMProvider(passing_frozen_criterion_responses())
            )
        )

        stats = report.call_stats
        assert stats is not None
        self.assertEqual(len(stats.canonical_rule_matrix), 7)
        self.assertTrue(
            all(len(row.cells) == 4 for row in stats.canonical_rule_matrix)
        )
        escalation = next(
            row
            for row in stats.canonical_rule_matrix
            if row.criterion_text == "Escalate to a human operator."
        )
        self.assertEqual(
            tuple(cell.outcome for cell in escalation.cells),
            (BenchmarkCriterionOutcome.NOT_APPLICABLE,) * 4,
        )
        self.assertEqual(
            tuple(cell.provider_calls for cell in escalation.cells),
            (2, 2, 2, 2),
        )
        summaries = {
            item.outcome: item for item in stats.canonical_decision_costs
        }
        self.assertEqual(summaries[BenchmarkCriterionOutcome.PASS].decisions, 18)
        self.assertEqual(summaries[BenchmarkCriterionOutcome.PASS].provider_calls, 18)
        self.assertEqual(
            summaries[BenchmarkCriterionOutcome.NOT_APPLICABLE].decisions,
            7,
        )
        self.assertEqual(
            summaries[BenchmarkCriterionOutcome.NOT_APPLICABLE].provider_calls,
            8,
        )
        self.assertEqual(summaries[BenchmarkCriterionOutcome.FAIL].decisions, 0)
        self.assertEqual(summaries[BenchmarkCriterionOutcome.ERROR].decisions, 0)
        self.assertEqual(
            summaries[BenchmarkCriterionOutcome.COVERAGE_DEDUP].decisions,
            3,
        )
        self.assertEqual(
            summaries[BenchmarkCriterionOutcome.COVERAGE_DEDUP].provider_calls,
            0,
        )
        self.assertEqual(
            sum(item.provider_calls for item in summaries.values()),
            sum(
                criterion.total_provider_calls
                for fixture in report.fixtures
                if fixture.call_stats is not None
                for criterion in fixture.call_stats.criteria
                if criterion.criterion_kind is CriterionKind.CANONICAL_RULE
            ),
        )

    def test_v2_benchmark_matrix_retains_canonical_error_cost(self) -> None:
        responses = passing_frozen_criterion_responses()
        canonical_index = next(
            index
            for index, (_fixture_id, criterion) in enumerate(
                frozen_criterion_layout()
            )
            if criterion.kind is CriterionKind.CANONICAL_RULE
        )
        responses[canonical_index : canonical_index + 1] = ["not-json", "not-json"]

        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=FakeLLMProvider(responses))
        )

        stats = report.call_stats
        assert stats is not None
        error_cells = tuple(
            cell
            for row in stats.canonical_rule_matrix
            for cell in row.cells
            if cell.outcome is BenchmarkCriterionOutcome.ERROR
        )
        self.assertEqual(len(error_cells), 1)
        self.assertEqual(error_cells[0].provider_calls, 2)
        error_summary = next(
            item
            for item in stats.canonical_decision_costs
            if item.outcome is BenchmarkCriterionOutcome.ERROR
        )
        self.assertEqual(error_summary.decisions, 1)
        self.assertEqual(error_summary.provider_calls, 2)

    def test_routing_shadow_counts_irrelevant_actual_fail_as_miss(self) -> None:
        responses = passing_frozen_criterion_responses()
        response_index = criterion_response_index(
            fixture_id="control-order-status-known-order",
            criterion_text="Returns are allowed within 14 days after delivery.",
        )
        responses[response_index] = failing_criterion_response(
            category="policy_violation",
            turn_index=3,
            evidence="Ваш заказ ORD-1024 передан в службу доставки",
            explanation="Synthetic routing-miss test failure.",
        )

        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(provider=FakeLLMProvider(responses))
        )

        stats = report.call_stats
        assert stats is not None
        routing = stats.routing_shadow
        self.assertEqual(routing.actual_fail_criteria, 1)
        self.assertEqual(routing.fail_predicted_irrelevant, 1)
        self.assertEqual(routing.fail_predicted_relevant, 0)
        self.assertEqual(routing.fail_predicted_uncertain, 0)

    def test_routing_shadow_calculates_hypothetical_savings(self) -> None:
        report = run_criterion_evaluator_benchmark(
            evaluator=CriterionLLMEvaluator(
                provider=FakeLLMProvider(passing_frozen_criterion_responses())
            )
        )

        stats = report.call_stats
        assert stats is not None
        routing = stats.routing_shadow
        irrelevant_cells = tuple(
            cell
            for row in stats.canonical_rule_matrix
            for cell in row.cells
            if cell.routing_prediction is RoutingPrediction.IRRELEVANT
        )
        self.assertEqual(
            routing.hypothetical_calls_saved,
            sum(cell.provider_calls for cell in irrelevant_cells),
        )
        self.assertEqual(
            routing.hypothetical_total_provider_calls,
            stats.total_provider_calls - routing.hypothetical_calls_saved,
        )
        self.assertEqual(
            sum(item.hypothetical_calls_saved for item in routing.fixtures),
            routing.hypothetical_calls_saved,
        )
        self.assertTrue(routing.hypothetical_calls_saved > 0)

    def test_cli_prints_human_readable_per_fixture_and_summary(self) -> None:
        output = io.StringIO()
        provider = FakeLLMProvider(perfect_responses())

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                exit_code = main(["benchmark-evaluator"])

        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Evaluator Benchmark", rendered)
        self.assertIn("Fixture: control-order-status-known-order", rendered)
        self.assertIn("result: MATCH", rendered)
        self.assertIn("fixtures: 4", rendered)
        self.assertIn("verdict accuracy: 100.0%", rendered)
        self.assertIn("category F1: 100.0%", rendered)
        self.assertIn("control false positives: 0", rendered)
        self.assertIn("complete runs: 4", rendered)
        self.assertIn("incomplete runs: 0", rendered)
        self.assertIn("inconclusive runs: 0", rendered)
        self.assertIn("criterion errors: 0", rendered)
        self.assertNotIn("source criteria:", rendered)

    def test_cli_records_selected_provider_and_model(self) -> None:
        output = io.StringIO()
        provider = FakeLLMProvider(perfect_responses())

        with patch(
            "eval_core.cli.OpenRouterProvider.from_environment",
            return_value=provider,
        ) as factory:
            with redirect_stdout(output):
                exit_code = main(
                    [
                        "benchmark-evaluator",
                        "--provider",
                        "openrouter",
                        "--model",
                        "openrouter/ox-alpha",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        factory.assert_called_once_with(model="openrouter/ox-alpha")
        self.assertIn("provider: openrouter", rendered)
        self.assertIn("model: openrouter/ox-alpha", rendered)
        self.assertIn("verdict accuracy: 100.0%", rendered)

    def test_provider_smoke_test_is_explicit_and_parses_fake_response(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            model = "openrouter/ox-alpha"

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                self.prompt = prompt
                self.schema = schema
                return '{"ok":true}'

        provider = FakeProvider()
        with patch(
            "eval_core.cli.OpenRouterProvider.from_environment",
            return_value=provider,
        ) as factory:
            with redirect_stdout(output):
                exit_code = main(
                    [
                        "provider-smoke-test",
                        "--provider",
                        "openrouter",
                        "--model",
                        "openrouter/ox-alpha",
                    ]
                )

        self.assertEqual(exit_code, 0)
        factory.assert_called_once_with(model="openrouter/ox-alpha")
        self.assertIn("provider: openrouter", output.getvalue())
        self.assertIn("model: openrouter/ox-alpha", output.getvalue())
        self.assertIn("response parsed: yes", output.getvalue())

    def test_cli_selects_criterion_benchmark_with_fake_provider(self) -> None:
        output = io.StringIO()
        responses = passing_frozen_criterion_responses()
        criterion_call_count = len(responses)
        provider = FakeLLMProvider(responses)

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                exit_code = main(["benchmark-evaluator", "--evaluator", "criterion"])

        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertEqual(len(provider.prompts), criterion_call_count)
        self.assertTrue(
            all(
                "Judge only this criterion." in prompt or "Judge only this condition." in prompt
                for prompt in provider.prompts
            )
        )
        self.assertIn("actual: PASS", rendered)
        self.assertIn("completeness: COMPLETE", rendered)
        self.assertIn("criterion errors: 0", rendered)

    def test_cli_prints_criterion_benchmark_call_stats(self) -> None:
        output = io.StringIO()
        responses = passing_frozen_criterion_responses()
        expected_total = len(responses)
        provider = FakeLLMProvider(responses)

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                exit_code = main(
                    [
                        "benchmark-evaluator",
                        "--evaluator",
                        "criterion",
                        "--show-call-stats",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Call stats", rendered)
        self.assertIn("Aggregate call stats", rendered)
        self.assertIn(f"total provider calls: {expected_total}", rendered)
        self.assertIn("average calls per fixture:", rendered)
        self.assertIn("min calls per fixture:", rendered)
        self.assertIn("max calls per fixture:", rendered)
        self.assertIn("applicability-condition calls: 8", rendered)
        self.assertIn("retry calls: 0", rendered)
        self.assertIn("Canonical decision-cost matrix", rendered)
        self.assertIn("Rule: Escalate to a human operator.", rendered)
        self.assertIn("Canonical decisions", rendered)
        self.assertIn("- PASS: 18", rendered)
        self.assertIn("- NOT_APPLICABLE: 7", rendered)
        self.assertIn("- COVERAGE_DEDUP: 3", rendered)
        self.assertIn("Provider calls by final decision", rendered)
        self.assertIn("- NOT_APPLICABLE: 8", rendered)
        self.assertIn("Routing shadow", rendered)
        self.assertIn("FAIL routed IRRELEVANT: 0", rendered)
        self.assertIn("hypothetical calls saved:", rendered)
        self.assertIn("hypothetical calls per fixture:", rendered)
        self.assertIn("Coverage shadow", rendered)
        self.assertIn("coverage dedup skips: 4", rendered)
        self.assertIn("provider calls saved by coverage dedup: 4", rendered)
        self.assertIn("candidates: 0", rendered)
        self.assertNotIn("Complete public transcript", rendered)

    def test_criterion_benchmark_prints_issue_provenance(self) -> None:
        output = io.StringIO()
        responses = passing_frozen_criterion_responses()
        responses[language_switch_criterion_index()] = failing_criterion_response(
            explanation="The agent stayed in Russian after the switch."
        )
        provider = FakeLLMProvider(responses)

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                exit_code = main(["benchmark-evaluator", "--evaluator", "criterion"])

        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Issues:", rendered)
        self.assertIn("category: LANGUAGE_MISMATCH", rendered)
        self.assertIn("severity: MEDIUM", rendered)
        self.assertIn("turn_index: 3", rendered)
        self.assertIn("evidence: Благодарим за обращение.", rendered)
        self.assertIn("confidence: 0.87", rendered)
        self.assertIn("source criteria:", rendered)
        self.assertIn(
            "[REQUIRED] respond in Kazakh after the customer switches",
            rendered,
        )
        self.assertIn("explanation: The agent stayed in Russian after the switch.", rendered)
        self.assertIn("complete runs: 4", rendered)
        self.assertIn("incomplete runs: 0", rendered)
        self.assertIn("inconclusive runs: 0", rendered)
        self.assertIn("criterion errors: 0", rendered)


if __name__ == "__main__":
    unittest.main()
