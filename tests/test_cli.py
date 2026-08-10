import io
import unittest
from contextlib import redirect_stdout

from eval_core.cli import main


class CliTests(unittest.TestCase):
    def test_info_command_returns_current_milestone(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["info"])

        self.assertEqual(result, 0)
        self.assertIn("Eval Core", output.getvalue())
        self.assertIn("Milestone 2", output.getvalue())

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
        self.assertIn("Scenario:\norder_status_without_number", rendered)
        self.assertIn("USER: Где мой заказ?", rendered)
        self.assertIn("AGENT: Хорошо, передаю оператору.", rendered)
        self.assertIn("reason: AGENT_ENDED", rendered)
        self.assertIn("messages: 6", rendered)


if __name__ == "__main__":
    unittest.main()
