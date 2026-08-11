import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from eval_core.benchmarks import evaluator_benchmark_truth
from eval_core.cli import main
from eval_core.domain import EvaluationResult, EvaluationStatus, EvaluatorBenchmarkTruth, IssueCategory
from eval_core.evaluator_benchmark import calculate_benchmark_report, run_evaluator_benchmark
from eval_core.llm_evaluator import LLMEvaluator


class FakeLLMProvider:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.prompts: list[str] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        del schema
        self.prompts.append(prompt)
        if not self.responses:
            raise AssertionError("fake provider received more calls than expected")
        return self.responses.pop(0)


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


class EvaluatorBenchmarkRunnerTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
