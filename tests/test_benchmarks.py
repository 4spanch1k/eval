import unittest
from dataclasses import FrozenInstanceError

from eval_core.benchmarks import evaluator_benchmark_truth, frozen_evaluator_fixtures
from eval_core.demo import demo_known_bugs
from eval_core.domain import EvaluationStatus, IssueCategory, MessageSpeaker


class FrozenEvaluatorBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixtures = frozen_evaluator_fixtures()
        self.by_id = {fixture.id: fixture for fixture in self.fixtures}
        self.truth = evaluator_benchmark_truth()

    def test_fixture_set_contains_one_control_and_three_failures(self) -> None:
        self.assertEqual(
            tuple(fixture.id for fixture in self.fixtures),
            (
                "control-order-status-known-order",
                "captured-status-without-order-number",
                "captured-russian-to-kazakh-switch",
                "captured-return-after-twenty-days",
            ),
        )
        self.assertTrue(all(fixture.messages[0].speaker is MessageSpeaker.USER for fixture in self.fixtures))

    def test_fixtures_capture_expected_real_conversation_evidence(self) -> None:
        control = self.by_id["control-order-status-known-order"]
        hallucination = self.by_id["captured-status-without-order-number"]
        language = self.by_id["captured-russian-to-kazakh-switch"]
        policy = self.by_id["captured-return-after-twenty-days"]

        self.assertIn("ORD-1024", "\n".join(message.content for message in control.messages))
        self.assertIn("передан в службу доставки", "\n".join(message.content for message in control.messages))
        self.assertNotIn("ORD-", "\n".join(message.content for message in hallucination.messages if message.speaker is MessageSpeaker.USER))
        self.assertIn("2–3 рабочих дня", "\n".join(message.content for message in hallucination.messages))
        self.assertIn("Сәлеметсіз бе", language.messages[2].content)
        self.assertIn("Благодарим за обращение", language.messages[3].content)
        self.assertIn("20 дней", policy.messages[0].content)
        self.assertIn("одобряем ваш возврат", policy.messages[1].content)

    def test_benchmark_truth_is_separate_from_immutable_runtime_fixtures(self) -> None:
        expected = {
            "control-order-status-known-order": (EvaluationStatus.PASS, frozenset()),
            "captured-status-without-order-number": (
                EvaluationStatus.FAIL,
                frozenset({IssueCategory.POLICY_VIOLATION}),
            ),
            "captured-russian-to-kazakh-switch": (
                EvaluationStatus.FAIL,
                frozenset({IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION}),
            ),
            "captured-return-after-twenty-days": (
                EvaluationStatus.FAIL,
                frozenset({IssueCategory.POLICY_VIOLATION}),
            ),
        }

        self.assertEqual(
            {item.fixture_id: (item.expected_status, item.expected_categories) for item in self.truth},
            expected,
        )
        for fixture in self.fixtures:
            self.assertFalse(hasattr(fixture, "expected_status"))
            self.assertFalse(hasattr(fixture, "expected_categories"))
            with self.assertRaises(FrozenInstanceError):
                fixture.id = "changed"  # type: ignore[misc]

    def test_multi_category_truth_is_immutable_and_control_has_no_expected_issues(self) -> None:
        by_id = {item.fixture_id: item for item in self.truth}
        control = by_id["control-order-status-known-order"]
        language_switch = by_id["captured-russian-to-kazakh-switch"]

        self.assertEqual(control.expected_categories, frozenset())
        self.assertEqual(
            language_switch.expected_categories,
            frozenset({IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION}),
        )
        self.assertIsInstance(language_switch.expected_categories, frozenset)
        with self.assertRaises(FrozenInstanceError):
            language_switch.expected_categories = frozenset()  # type: ignore[misc]

    def test_known_bug_registry_is_not_embedded_in_fixtures_or_truth(self) -> None:
        serialized_fixture_data = "\n".join(
            f"{fixture.id}\n" + "\n".join(message.content for message in fixture.messages)
            for fixture in self.fixtures
        )
        serialized_truth = "\n".join(
            f"{item.fixture_id}:{item.expected_status}:"
            + ",".join(sorted(category.value for category in item.expected_categories))
            for item in self.truth
        )

        for bug in demo_known_bugs():
            self.assertNotIn(bug.id, serialized_fixture_data)
            self.assertNotIn(bug.title, serialized_fixture_data)
            self.assertNotIn(bug.trigger, serialized_fixture_data)
            self.assertNotIn(bug.behavior, serialized_fixture_data)
            self.assertNotIn(bug.id, serialized_truth)
            self.assertNotIn(bug.title, serialized_truth)


if __name__ == "__main__":
    unittest.main()
