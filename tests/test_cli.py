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
        self.assertIn("Milestone 0", output.getvalue())

    def test_future_commands_are_explicitly_unavailable(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["run"])

        self.assertEqual(result, 2)
        self.assertIn("not implemented", output.getvalue())


if __name__ == "__main__":
    unittest.main()
