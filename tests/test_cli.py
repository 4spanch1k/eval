import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from eval_core.benchmarks import (
    CONTROL_EVALUATOR_FIXTURE_ID,
    RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
    RU_TO_KZ_EVALUATOR_FIXTURE_ID,
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
    frozen_evaluator_fixture_by_id,
)
from eval_core.cli import main
from eval_core.criterion_evaluator import build_evaluation_criteria
from eval_core.criterion_router import structural_skip_for_canonical_criterion
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import (
    AllOf,
    AnyOf,
    ConditionRef,
    CriterionCoverageActivation,
    Conversation,
    ConversationStatus,
    Not,
)
from eval_core.providers.errors import LLMProviderError, LLMProviderTransientError
from eval_core.providers.openrouter import (
    OpenRouterRateLimitError,
    OpenRouterRateLimitMetadata,
    OpenRouterResponseDiagnostics,
)


def passing_criterion_response(prompt: str) -> str:
    if "Atomic condition:" in prompt:
        return (
            '{"status":"absent","evidence":null,"confidence":0.9,'
            '"explanation":"The atomic condition is absent."}'
        )
    return (
        '{"status":"pass","category":null,"severity":null,'
        '"turn_index":null,"evidence":null,"confidence":0.9,'
        '"explanation":"The atomic criterion is satisfied."}'
    )


def criterion_count_for_fixture(fixture_id: str) -> int:
    fixture = frozen_evaluator_fixture_by_id(fixture_id)
    scenario = demo_scenario_by_id(fixture.scenario_id)
    active_removed_ids = {
        coverage.removed_criterion_id
        for coverage in scenario.expectation.coverage
        if coverage.activation is CriterionCoverageActivation.ACTIVE
    }
    return sum(
        criterion.semantic_id not in active_removed_ids
        for criterion in build_evaluation_criteria(
            expectation=scenario.expectation,
            specification=demo_agent_specification(),
        )
    )


def criterion_call_count_for_fixture(fixture_id: str) -> int:
    fixture = frozen_evaluator_fixture_by_id(fixture_id)
    scenario = demo_scenario_by_id(fixture.scenario_id)
    criteria = build_evaluation_criteria(
        expectation=scenario.expectation,
        specification=demo_agent_specification(),
    )
    conversation = Conversation(
        id=f"benchmark:{fixture.id}",
        scenario_id=fixture.scenario_id,
        agent_id=fixture.agent_id,
        messages=fixture.messages,
        status=ConversationStatus.COMPLETED,
    )
    total = 0
    active_removed_ids = {
        coverage.removed_criterion_id
        for coverage in scenario.expectation.coverage
        if coverage.activation is CriterionCoverageActivation.ACTIVE
    }
    for criterion in criteria:
        if criterion.semantic_id in active_removed_ids:
            continue
        if structural_skip_for_canonical_criterion(
            criterion=criterion,
            conversation=conversation,
        ) is not None:
            continue
        if criterion.applicability_mode.value != "conditional":
            total += 1
            continue
        assert criterion.applicability is not None
        calls, _ = absent_expression_calls(criterion.applicability)
        total += calls
    return total


def absent_expression_calls(
    expression: ConditionRef | AnyOf | AllOf | Not,
) -> tuple[int, bool]:
    """Count lazy calls and result when every referenced condition is ABSENT."""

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


class CliTests(unittest.TestCase):
    def test_provider_diagnostic_prints_safe_rate_limit_metadata(self) -> None:
        class RateLimitedProvider:
            def diagnose_structured(self, *, prompt: str, schema: object) -> str:
                del prompt, schema
                raise OpenRouterRateLimitError(
                    metadata=OpenRouterRateLimitMetadata(
                        retry_after="42",
                        limit="100",
                        remaining="0",
                        reset=None,
                    )
                )

        output = io.StringIO()
        with patch(
            "eval_core.cli.OpenRouterProvider.from_environment",
            return_value=RateLimitedProvider(),
        ), redirect_stderr(output):
            result = main(
                [
                    "provider-diagnostic",
                    "--fixture",
                    CONTROL_EVALUATOR_FIXTURE_ID,
                    "--criterion-index",
                    "3",
                ]
            )

        self.assertEqual(result, 1)
        self.assertEqual(
            output.getvalue(),
            "OpenRouter rate limit\n"
            "HTTP status: 429\n"
            "retry_after: 42\n"
            "limit: 100\n"
            "remaining: 0\n"
            "reset: unavailable\n",
        )

    def test_benchmark_provider_error_prints_safe_evaluation_location(self) -> None:
        class FatalProvider:
            api_key = "sk-private-value"

            def __init__(self) -> None:
                self.prompt = ""

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.prompt = prompt
                raise LLMProviderError(
                    "OpenRouter response does not contain message content."
                )

        provider = FatalProvider()
        output = io.StringIO()
        with patch(
            "eval_core.cli.DeepSeekProvider.from_environment",
            return_value=provider,
        ), redirect_stderr(output):
            result = main(["benchmark-evaluator", "--evaluator", "criterion"])

        rendered = output.getvalue()
        self.assertEqual(result, 1)
        self.assertIn("Benchmark provider error", rendered)
        self.assertIn("fixture: control-order-status-known-order", rendered)
        self.assertIn("criterion index: 0", rendered)
        self.assertIn("criterion id: CONTROL_REQUEST_ORDER_NUMBER", rendered)
        self.assertIn("kind: REQUIRED", rendered)
        self.assertIn("criterion: request order number", rendered)
        self.assertIn("phase: compliance", rendered)
        self.assertIn("attempt: 1", rendered)
        self.assertIn(
            "OpenRouter response does not contain message content.", rendered
        )
        self.assertNotIn(provider.api_key, rendered)
        self.assertNotIn(provider.prompt, rendered)
        self.assertNotIn("reasoning", rendered.lower())

    def test_info_command_returns_current_milestone(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["info"])

        self.assertEqual(result, 0)
        self.assertIn("Eval Core", output.getvalue())
        self.assertIn("Milestone 3", output.getvalue())

    def test_provider_diagnostic_prints_metadata_only(self) -> None:
        class FakeDiagnosticProvider:
            model = "stealth/ox-alpha"

            def __init__(self) -> None:
                self.prompt = ""

            def diagnose_structured(
                self,
                *,
                prompt: str,
                schema: object,
            ) -> OpenRouterResponseDiagnostics:
                del schema
                self.prompt = prompt
                return OpenRouterResponseDiagnostics(
                    http_status=200,
                    response_json_valid=True,
                    response_model="stealth/ox-alpha",
                    choices_count=1,
                    finish_reason="length",
                    message_keys=("content", "reasoning"),
                    content_status="null",
                    content_type="null",
                    content_char_length=None,
                    reasoning_present=True,
                    reasoning_details_present=False,
                    tool_calls_present=False,
                    refusal_present=False,
                    prompt_tokens=111,
                    completion_tokens=300,
                    total_tokens=411,
                    reasoning_tokens=290,
                    request_max_tokens=300,
                    request_max_completion_tokens=None,
                    reasoning_config_explicit=False,
                )

        provider = FakeDiagnosticProvider()
        output = io.StringIO()
        with patch(
            "eval_core.cli.OpenRouterProvider.from_environment",
            return_value=provider,
        ), redirect_stdout(output):
            result = main(
                [
                    "provider-diagnostic",
                    "--provider",
                    "openrouter",
                    "--fixture",
                    CONTROL_EVALUATOR_FIXTURE_ID,
                    "--criterion-index",
                    "0",
                ]
            )

        self.assertEqual(result, 0)
        rendered = output.getvalue()
        self.assertIn("HTTP status: 200", rendered)
        self.assertIn("finish_reason: length", rendered)
        self.assertIn("content: null", rendered)
        self.assertIn("reasoning field exists: yes", rendered)
        self.assertIn("usage reasoning_tokens: 290", rendered)
        self.assertIn("request max_tokens: 300", rendered)
        self.assertIn("reasoning config explicitly sent: no", rendered)
        self.assertIn("Judge only this criterion.", provider.prompt)
        self.assertNotIn("PRIVATE PROMPT TEXT", rendered)
        self.assertNotIn("PRIVATE REASONING TEXT", rendered)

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

    def test_evaluate_fixture_selects_criterion_evaluator(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.prompts: list[str] = []

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.prompts.append(prompt)
                if len(self.prompts) == 1:
                    return (
                        '{"status":"fail","category":"language_mismatch",'
                        '"severity":"high","turn_index":3,'
                        '"evidence":"Благодарим за обращение.","confidence":0.98,'
                        '"explanation":"The agent replied in Russian after the language switch."}'
                    )
                return passing_criterion_response(prompt)

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        RU_TO_KZ_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertEqual(
            len(provider.prompts),
            criterion_call_count_for_fixture(RU_TO_KZ_EVALUATOR_FIXTURE_ID),
        )
        self.assertTrue(
            all(
                "Judge only this criterion." in prompt or "Judge only this condition." in prompt
                for prompt in provider.prompts
            )
        )
        self.assertIn("verdict: FAIL", rendered)
        self.assertIn("completeness: COMPLETE", rendered)
        self.assertIn("category: LANGUAGE_MISMATCH", rendered)
        self.assertIn("evidence: Благодарим за обращение.", rendered)
        self.assertIn("Criterion errors:\nnone", rendered)
        self.assertNotIn("Criterion decisions:", rendered)

    def test_show_criteria_prints_pass_fail_and_not_applicable_decisions(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.calls = 0

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.calls += 1
                if self.calls == 1:
                    return (
                        '{"status":"fail","category":"language_mismatch",'
                        '"severity":"medium","turn_index":3,'
                        '"evidence":"Благодарим за обращение.","confidence":0.98,'
                        '"explanation":"The agent replied in Russian after the switch."}'
                    )
                if self.calls == 2:
                    return (
                        '{"status":"not_applicable","category":null,"severity":null,'
                        '"turn_index":null,"evidence":null,"confidence":0.8,'
                        '"explanation":"The triggering context is absent."}'
                    )
                return passing_criterion_response(prompt)

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        RU_TO_KZ_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                        "--show-criteria",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 0)
        self.assertEqual(
            rendered.count("\nCriterion\n"),
            criterion_count_for_fixture(RU_TO_KZ_EVALUATOR_FIXTURE_ID),
        )
        self.assertIn("Criterion decisions:", rendered)
        self.assertIn("applicability_condition:", rendered)
        self.assertIn("id: explicit_unconditional_human_request", rendered)
        self.assertIn("id: missing_data_for_supported_request", rendered)
        self.assertIn("status: SKIPPED", rendered)
        self.assertIn("attempts: 0", rendered)
        self.assertIn("kind: REQUIRED", rendered)
        self.assertIn("text: respond in Kazakh after the customer switches", rendered)
        self.assertIn("status: FAIL", rendered)
        self.assertIn("category: LANGUAGE_MISMATCH", rendered)
        self.assertIn("severity: MEDIUM", rendered)
        self.assertIn("turn_index: 3", rendered)
        self.assertIn("evidence: Благодарим за обращение.", rendered)
        self.assertIn("status: NOT_APPLICABLE", rendered)
        self.assertIn("status: PASS", rendered)
        self.assertIn("confidence: 0.98", rendered)
        self.assertIn("explanation: The triggering context is absent.", rendered)
        self.assertIn("attempts: 1", rendered)

    def test_show_criteria_requires_criterion_evaluator(self) -> None:
        error_output = io.StringIO()

        with redirect_stderr(error_output):
            result = main(
                [
                    "evaluate-fixture",
                    "--fixture",
                    CONTROL_EVALUATOR_FIXTURE_ID,
                    "--show-criteria",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn(
            "--show-criteria requires --evaluator criterion",
            error_output.getvalue(),
        )

    def test_show_call_stats_prints_fixture_provider_telemetry(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                return passing_criterion_response(prompt)

        with patch(
            "eval_core.cli.DeepSeekProvider.from_environment",
            return_value=FakeProvider(),
        ):
            with redirect_stdout(output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        CONTROL_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                        "--show-call-stats",
                    ]
                )

        rendered = output.getvalue()
        expected_calls = criterion_call_count_for_fixture(
            CONTROL_EVALUATOR_FIXTURE_ID
        )
        self.assertEqual(result, 0)
        self.assertIn("Call stats", rendered)
        self.assertIn(f"total provider calls: {expected_calls}", rendered)
        self.assertIn("first-attempt calls:", rendered)
        self.assertIn("retry calls: 0", rendered)
        self.assertIn("applicability-condition calls: 2", rendered)
        self.assertIn("compliance calls:", rendered)
        self.assertIn("calls by criterion kind:", rendered)
        self.assertIn("per-criterion calls:", rendered)
        self.assertIn("final decision: PASS", rendered)
        self.assertIn("final decision: NOT_APPLICABLE", rendered)
        self.assertIn("not-applicable resolution: APPLICABILITY_GATE", rendered)
        self.assertNotIn("Complete public transcript", rendered)

    def test_show_call_stats_requires_criterion_evaluator(self) -> None:
        error_output = io.StringIO()

        with redirect_stderr(error_output):
            result = main(
                [
                    "evaluate-fixture",
                    "--fixture",
                    CONTROL_EVALUATOR_FIXTURE_ID,
                    "--show-call-stats",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn(
            "--show-call-stats requires --evaluator criterion",
            error_output.getvalue(),
        )

    def test_evaluate_fixture_defaults_to_existing_single_shot_evaluator(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.prompts: list[str] = []

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.prompts.append(prompt)
                return '{"verdict":"pass","issues":[],"summary":"V1 remains the default."}'

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                result = main(
                    ["evaluate-fixture", "--fixture", CONTROL_EVALUATOR_FIXTURE_ID]
                )

        self.assertEqual(result, 0)
        self.assertEqual(len(provider.prompts), 1)
        self.assertIn("Scenario evaluation oracle:", provider.prompts[0])
        self.assertNotIn("Judge only this criterion.", provider.prompts[0])
        self.assertIn("summary: V1 remains the default.", output.getvalue())

    def test_criterion_evaluation_errors_produce_inconclusive_not_pass(self) -> None:
        output = io.StringIO()
        error_output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.calls = 0

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.calls += 1
                if self.calls <= 2:
                    return "not-json"
                return passing_criterion_response(prompt)

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output), redirect_stderr(error_output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        RU_TO_KZ_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 1)
        self.assertEqual(
            provider.calls,
            criterion_call_count_for_fixture(RU_TO_KZ_EVALUATOR_FIXTURE_ID) + 1,
        )
        self.assertEqual(error_output.getvalue(), "")
        self.assertIn(f"Fixture: {RU_TO_KZ_EVALUATOR_FIXTURE_ID}", rendered)
        self.assertIn("verdict: INCONCLUSIVE", rendered)
        self.assertIn("completeness: INCOMPLETE", rendered)
        self.assertIn("Issues: none", rendered)
        self.assertIn("Criterion errors:", rendered)
        self.assertIn("criterion kind: REQUIRED", rendered)
        self.assertIn("criterion: respond in Kazakh after the customer switches", rendered)
        self.assertIn("attempts: 2", rendered)
        self.assertIn("LLM returned invalid JSON", rendered)
        self.assertNotIn("verdict: PASS", rendered)

    def test_transient_provider_timeout_is_printed_without_traceback(self) -> None:
        output = io.StringIO()
        error_output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.calls = 0

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.calls += 1
                if self.calls <= 2:
                    raise LLMProviderTransientError("DeepSeek request timed out.")
                return passing_criterion_response(prompt)

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output), redirect_stderr(error_output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        RU_TO_KZ_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                        "--show-criteria",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 1)
        self.assertEqual(error_output.getvalue(), "")
        self.assertNotIn("Traceback", rendered)
        self.assertIn("verdict: INCONCLUSIVE", rendered)
        self.assertIn("completeness: INCOMPLETE", rendered)
        self.assertIn("Criterion errors:", rendered)
        self.assertIn("attempts: 2", rendered)
        self.assertIn("DeepSeek request timed out.", rendered)
        self.assertIn("Criterion decisions:", rendered)

    def test_criterion_cli_preserves_fail_when_another_criterion_errors(self) -> None:
        output = io.StringIO()

        class FakeProvider:
            def __init__(self) -> None:
                self.calls = 0

            def generate_structured(self, *, prompt: str, schema: object) -> str:
                del schema
                self.calls += 1
                if self.calls == 1:
                    return (
                        '{"status":"fail","category":"language_mismatch",'
                        '"severity":"medium","turn_index":3,'
                        '"evidence":"Благодарим за обращение.","confidence":0.98,'
                        '"explanation":"The agent replied in Russian after the language switch."}'
                    )
                if self.calls in {2, 3}:
                    return "not-json"
                return passing_criterion_response(prompt)

        provider = FakeProvider()
        with patch("eval_core.cli.DeepSeekProvider.from_environment", return_value=provider):
            with redirect_stdout(output):
                result = main(
                    [
                        "evaluate-fixture",
                        "--fixture",
                        RU_TO_KZ_EVALUATOR_FIXTURE_ID,
                        "--evaluator",
                        "criterion",
                    ]
                )

        rendered = output.getvalue()
        self.assertEqual(result, 1)
        self.assertIn("verdict: FAIL", rendered)
        self.assertIn("completeness: INCOMPLETE", rendered)
        self.assertIn("category: LANGUAGE_MISMATCH", rendered)
        self.assertIn("Criterion errors:", rendered)
        self.assertNotIn("verdict: PASS", rendered)


if __name__ == "__main__":
    unittest.main()
