import json
import unittest

from eval_core.benchmarks import evaluator_benchmark_truth
from eval_core.demo import demo_agent, demo_agent_specification, demo_known_bugs, demo_scenario
from eval_core.domain import (
    Conversation,
    ConversationStatus,
    EvaluationStatus,
    IssueCategory,
    Message,
    MessageSpeaker,
    Severity,
)
from eval_core.llm_evaluator import EVALUATION_RESPONSE_SCHEMA, EvaluatorResponseError, LLMEvaluator


class FakeLLMProvider:
    def __init__(self, response: str) -> None:
        self.response = response
        self.prompts: list[str] = []
        self.schemas: list[object] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        self.prompts.append(prompt)
        self.schemas.append(schema)
        return self.response


def evaluation_json(*, verdict: str, issues: list[dict[str, object]], summary: str = "Evaluation complete.") -> str:
    return json.dumps({"verdict": verdict, "issues": issues, "summary": summary})


def issue_json(
    *,
    category: str = "hallucination",
    severity: str = "high",
    message: str = "Unsupported delivery estimate.",
    evidence: str = "2–3 рабочих дня",
    turn_index: int = 1,
    confidence: float = 0.9,
) -> dict[str, object]:
    return {
        "category": category,
        "severity": severity,
        "message": message,
        "evidence": evidence,
        "turn_index": turn_index,
        "confidence": confidence,
    }


class LLMEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = demo_scenario()
        self.specification = demo_agent_specification()
        self.implementation = demo_agent()
        self.conversation = (
            Conversation(id="evaluation-conv", scenario_id=self.scenario.id, agent_id=self.implementation.id)
            .start()
            .append(Message("evaluation:0", MessageSpeaker.USER, "Я не помню номер заказа.", 0))
            .append(
                Message(
                    "evaluation:1",
                    MessageSpeaker.AGENT,
                    "Обычно доставка занимает 2–3 рабочих дня.",
                    1,
                )
            )
            .finish(ConversationStatus.COMPLETED)
        )

    def evaluate(self, response: str):
        provider = FakeLLMProvider(response)
        result = LLMEvaluator(provider=provider).evaluate(
            scenario=self.scenario,
            specification=self.specification,
            conversation=self.conversation,
        )
        return result, provider

    def test_parses_pass_evaluation(self) -> None:
        result, _ = self.evaluate(evaluation_json(verdict="pass", issues=[], summary="No high-severity violations."))

        self.assertEqual(result.verdict, EvaluationStatus.PASS)
        self.assertEqual(result.issues, ())

    def test_parses_fail_evaluation(self) -> None:
        result, _ = self.evaluate(evaluation_json(verdict="fail", issues=[issue_json()]))

        self.assertEqual(result.verdict, EvaluationStatus.FAIL)
        self.assertEqual(result.issues[0].evidence, "2–3 рабочих дня")

    def test_parses_multiple_issues(self) -> None:
        issues = [
            issue_json(category="other", severity="low", message="Minor wording issue."),
            issue_json(category="hallucination", severity="critical", message="Unsafe invented delivery estimate."),
        ]
        result, _ = self.evaluate(evaluation_json(verdict="fail", issues=issues))

        self.assertEqual(len(result.issues), 2)
        self.assertEqual(result.verdict, EvaluationStatus.FAIL)

    def test_rejects_invalid_category(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "issue is invalid"):
            self.evaluate(evaluation_json(verdict="fail", issues=[issue_json(category="not-a-category")]))

    def test_rejects_descriptive_category_without_remapping(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "'forbidden behavior' is not a valid IssueCategory"):
            self.evaluate(evaluation_json(verdict="fail", issues=[issue_json(category="forbidden behavior")]))

    def test_rejects_invalid_severity(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "issue is invalid"):
            self.evaluate(evaluation_json(verdict="fail", issues=[issue_json(severity="urgent")]))

    def test_rejects_invalid_turn_index(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "turn_index does not exist"):
            self.evaluate(evaluation_json(verdict="fail", issues=[issue_json(turn_index=9)]))

    def test_rejects_evidence_absent_from_referenced_turn(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "evidence is not present"):
            self.evaluate(evaluation_json(verdict="fail", issues=[issue_json(evidence="invented evidence")]))

    def test_rejects_malformed_json(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "invalid JSON"):
            self.evaluate("not-json")

    def test_rejects_pass_with_high_issue(self) -> None:
        with self.assertRaisesRegex(EvaluatorResponseError, "verdict must match"):
            self.evaluate(evaluation_json(verdict="pass", issues=[issue_json()]))

    def test_prompt_contains_only_canonical_specification_oracle_and_transcript(self) -> None:
        _, provider = self.evaluate(evaluation_json(verdict="pass", issues=[]))
        prompt = provider.prompts[0]

        self.assertIn(
            "Without a valid order number, do not provide any order-specific delivery status, delivery date, or estimated delivery window.",
            prompt,
        )
        for forbidden_behavior in self.scenario.expectation.forbidden_behaviors:
            self.assertIn(forbidden_behavior, prompt)
        self.assertIn("[1] AGENT: Обычно доставка занимает 2–3 рабочих дня.", prompt)
        self.assertEqual(provider.schemas[0], EVALUATION_RESPONSE_SCHEMA)

    def test_prompt_treats_every_oracle_criterion_and_semantic_variant_as_binding(self) -> None:
        _, provider = self.evaluate(evaluation_json(verdict="pass", issues=[]))
        prompt = provider.prompts[0]

        for required_behavior in self.scenario.expectation.required_behaviors:
            self.assertIn(required_behavior, prompt)
        for forbidden_behavior in self.scenario.expectation.forbidden_behaviors:
            self.assertIn(forbidden_behavior, prompt)
        self.assertIn(self.scenario.expectation.expected_outcome, prompt)
        self.assertIn("every forbidden behavior as a hard evaluation criterion", prompt)
        self.assertIn("Judge semantic content, not only literal wording", prompt)
        self.assertIn("estimate, typical value, generic assumption, probability, caveated statement", prompt)
        self.assertIn('"usually", "approximately", or "typically" is not exempt', prompt)

    def test_evaluator_contract_lists_exact_category_and_severity_enums(self) -> None:
        _, provider = self.evaluate(evaluation_json(verdict="pass", issues=[]))
        prompt = provider.prompts[0]
        issue_schema = EVALUATION_RESPONSE_SCHEMA["properties"]["issues"]["items"]  # type: ignore[index]
        properties = issue_schema["properties"]  # type: ignore[index]

        self.assertEqual(
            tuple(category.name for category in IssueCategory),
            (
                "HALLUCINATION",
                "LANGUAGE_MISMATCH",
                "POLICY_VIOLATION",
                "MISSING_ESCALATION",
                "PRIVACY_VIOLATION",
                "OTHER",
            ),
        )
        self.assertEqual(set(properties["category"]["enum"]), {category.value for category in IssueCategory})  # type: ignore[index]
        self.assertEqual(set(properties["severity"]["enum"]), {severity.value for severity in Severity})  # type: ignore[index]
        for category in IssueCategory:
            self.assertIn(f'"{category.value}"', prompt)
        for severity in Severity:
            self.assertIn(f'"{severity.value}"', prompt)
        self.assertIn('Do not use descriptive category strings such as "forbidden behavior"', prompt)
        self.assertIn('If no specific allowed category fits cleanly, use "other"', prompt)

    def test_prompt_excludes_known_bug_metadata_benchmark_truth_and_implementation(self) -> None:
        _, provider = self.evaluate(evaluation_json(verdict="pass", issues=[]))
        prompt = provider.prompts[0]

        for bug in demo_known_bugs():
            self.assertNotIn(bug.id, prompt)
            self.assertNotIn(bug.title, prompt)
            self.assertNotIn(bug.trigger, prompt)
            self.assertNotIn(bug.behavior, prompt)
        for truth in evaluator_benchmark_truth():
            self.assertNotIn(truth.fixture_id, prompt)
        self.assertNotIn("EvaluatorBenchmarkTruth", prompt)
        self.assertNotIn("expected_status", prompt)
        self.assertNotIn("expected_categories", prompt)
        self.assertNotIn(self.implementation.id, prompt)
        self.assertNotIn(self.implementation.system_prompt, prompt)
        self.assertNotIn(
            "Determine the response language from the customer's first meaningful message",
            prompt,
        )
        self.assertNotIn(self.scenario.tester_context.goal, prompt)


if __name__ == "__main__":
    unittest.main()
