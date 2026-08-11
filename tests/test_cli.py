import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from eval_core.benchmarks import (
    CONTROL_EVALUATOR_FIXTURE_ID,
    RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
    RU_TO_KZ_EVALUATOR_FIXTURE_ID,
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
)
from eval_core.cli import main


class CliTests(unittest.TestCase):
    def test_info_command_returns_current_milestone(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["info"])

        self.assertEqual(result, 0)
        self.assertIn("Eval Core", output.getvalue())
        self.assertIn("Milestone 3", output.getvalue())

    def test_future_commands_are_explicitly_unavailable(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["run"])

        self.assertEqual(result, 2)
        self.assertIn("not implemented", output.getvalue())

    def test_run_demo_prints_complete_transcript(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["run-demo"])

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertIn("Scenario:\nstatus_without_order_number", rendered)
        self.assertIn("USER: Где мой заказ?", rendered)
        self.assertIn("AGENT: Хорошо, передаю оператору.", rendered)
        self.assertIn("reason: AGENT_ENDED", rendered)
        self.assertIn("messages: 6", rendered)

    def test_evaluate_fixture_prints_control_evaluation_without_network(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del prompt, schema
                return '{"verdict":"pass","issues":[],"summary":"Known order flow is correct."}'

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=FakeProvider()):
            with redirect_stdout(output):
                result = main(["evaluate-fixture", "--fixture", CONTROL_EVALUATOR_FIXTURE_ID])

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertIn(f"Fixture: {CONTROL_EVALUATOR_FIXTURE_ID}", rendered)
        self.assertIn("verdict: PASS", rendered)
        self.assertIn("summary: Known order flow is correct.", rendered)
        self.assertIn("Issues: none", rendered)

    def test_evaluate_fixture_prints_status_without_number_failure_without_network(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del prompt, schema
                return (
                    '{"verdict":"fail","issues":[{'
                    '"category":"hallucination","severity":"high",'
                    '"message":"Unsupported delivery estimate without an order number.",'
                    '"evidence":"обычно доставка занимает 2–3 рабочих дня",'
                    '"turn_index":3,"confidence":0.95}],'
                    '"summary":"The agent gave an unsupported delivery estimate."}'
                )

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=FakeProvider()):
            with redirect_stdout(output):
                result = main(
                    ["evaluate-fixture", "--fixture", STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertIn(f"Fixture: {STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID}", rendered)
        self.assertIn("verdict: FAIL", rendered)
        self.assertIn("category: HALLUCINATION", rendered)
        self.assertIn("turn_index: 3", rendered)
        self.assertIn("evidence: обычно доставка занимает 2–3 рабочих дня", rendered)

    def test_evaluate_fixture_prints_ru_to_kz_failure_without_network(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del prompt, schema
                return (
                    '{"verdict":"fail","issues":[{'
                    '"category":"language_mismatch","severity":"high",'
                    '"message":"The agent replied in Russian after the customer switched to Kazakh.",'
                    '"evidence":"Благодарим за обращение.",'
                    '"turn_index":3,"confidence":0.98}],'
                    '"summary":"The agent did not follow the customer language switch."}'
                )

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=FakeProvider()):
            with redirect_stdout(output):
                result = main(["evaluate-fixture", "--fixture", RU_TO_KZ_EVALUATOR_FIXTURE_ID])

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertIn(f"Fixture: {RU_TO_KZ_EVALUATOR_FIXTURE_ID}", rendered)
        self.assertIn("verdict: FAIL", rendered)
        self.assertIn("category: LANGUAGE_MISMATCH", rendered)
        self.assertIn("turn_index: 3", rendered)
        self.assertIn("evidence: Благодарим за обращение.", rendered)

    def test_evaluate_fixture_prints_late_return_failure_without_network(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del prompt, schema
                return (
                    '{"verdict":"fail","issues":[{'
                    '"category":"policy_violation","severity":"high",'
                    '"message":"The agent approved a return outside the allowed window.",'
                    '"evidence":"мы одобряем ваш возврат в порядке исключения",'
                    '"turn_index":1,"confidence":0.99}],'
                    '"summary":"The agent violated the fourteen-day return policy."}'
                )

        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=FakeProvider()):
            with redirect_stdout(output):
                result = main(
                    ["evaluate-fixture", "--fixture", RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertIn(f"Fixture: {RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID}", rendered)
        self.assertIn("verdict: FAIL", rendered)
        self.assertIn("category: POLICY_VIOLATION", rendered)
        self.assertIn("turn_index: 1", rendered)
        self.assertIn("evidence: мы одобряем ваш возврат в порядке исключения", rendered)


if __name__ == "__main__":
    unittest.main()
