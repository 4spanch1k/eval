from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence

from eval_core import __version__
from eval_core.benchmarks import (
    CONTROL_EVALUATOR_FIXTURE_ID,
    RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
    RU_TO_KZ_EVALUATOR_FIXTURE_ID,
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
    frozen_evaluator_fixture_by_id,
)
from eval_core.criterion_evaluator import (
    CriterionEvaluationRun,
    CriterionEvaluatorCallStats,
    CriterionLLMEvaluator,
    CRITERION_EVALUATION_RESPONSE_SCHEMA,
    build_evaluation_criteria,
)
from eval_core.demo import (
    DeterministicDummyAgentAdapter,
    DeterministicSyntheticTester,
    demo_agent,
    demo_agent_specification,
    demo_scenario,
    demo_scenario_by_id,
    demo_scenario_ids,
)
from eval_core.domain import (
    AgentImplementationConfig,
    Conversation,
    ConversationResult,
    ConversationStatus,
    CriterionEvaluationStatus,
    EvaluationResult,
    IssueCategory,
    Scenario,
)
from eval_core.evaluator_benchmark import (
    BenchmarkCriterionOutcome,
    BenchmarkProviderError,
    EvaluatorBenchmarkReport,
    run_criterion_evaluator_benchmark,
    run_evaluator_benchmark,
)
from eval_core.llm_agent import LLMAgentAdapter
from eval_core.llm_evaluator import EvaluatorResponseError, LLMEvaluator
from eval_core.llm_tester import LLMSyntheticTester
from eval_core.interfaces import LLMProvider
from eval_core.prompts import build_criterion_evaluator_prompt
from eval_core.providers import (
    DeepSeekProvider,
    LLMConfigurationError,
    LLMProviderError,
    OpenRouterProvider,
    OpenRouterRateLimitError,
)
from eval_core.providers.openrouter import OpenRouterResponseDiagnostics
from eval_core.runner import ConversationRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eval",
        description="Eval headless core CLI",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("info", help="show the current milestone and version")
    subparsers.add_parser("run-demo", help="run the deterministic in-memory demo conversation")
    subparsers.add_parser("run-llm-demo", help="run the demo with a DeepSeek-backed synthetic customer")
    agent_demo = subparsers.add_parser("run-agent-demo", help="run the demo with LLM tester and LLM agent")
    agent_demo.add_argument("--scenario", choices=demo_scenario_ids(), default="status_without_order_number")
    evaluator_demo = subparsers.add_parser("evaluate-fixture", help="evaluate the frozen control transcript with DeepSeek")
    evaluator_demo.add_argument(
        "--fixture",
        choices=(
            CONTROL_EVALUATOR_FIXTURE_ID,
            STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
            RU_TO_KZ_EVALUATOR_FIXTURE_ID,
            RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
        ),
        required=True,
    )
    evaluator_demo.add_argument(
        "--evaluator",
        choices=("single-shot", "criterion"),
        default="single-shot",
        help="select the evaluator implementation (default: single-shot)",
    )
    evaluator_demo.add_argument(
        "--show-criteria",
        action="store_true",
        help="print every atomic criterion decision (criterion evaluator only)",
    )
    evaluator_demo.add_argument(
        "--show-call-stats",
        action="store_true",
        help="print provider-call telemetry (criterion evaluator only)",
    )
    _add_provider_options(evaluator_demo)
    benchmark = subparsers.add_parser(
        "benchmark-evaluator",
        help="score the evaluator against all frozen fixtures",
    )
    benchmark.add_argument(
        "--evaluator",
        choices=("single-shot", "criterion"),
        default="single-shot",
        help="select the evaluator implementation (default: single-shot)",
    )
    benchmark.add_argument(
        "--show-call-stats",
        action="store_true",
        help="print provider-call telemetry (criterion evaluator only)",
    )
    _add_provider_options(benchmark)
    smoke_test = subparsers.add_parser(
        "provider-smoke-test",
        help="send one tiny non-sensitive structured request to a selected provider",
    )
    _add_provider_options(smoke_test)
    diagnostic = subparsers.add_parser(
        "provider-diagnostic",
        help="send one frozen criterion-shaped request and print response metadata only",
    )
    diagnostic.add_argument(
        "--provider",
        choices=("openrouter",),
        default="openrouter",
        help="the diagnostic is intentionally limited to OpenRouter",
    )
    diagnostic.add_argument(
        "--model",
        default=None,
        help="override the OpenRouter model; otherwise use OPENROUTER_MODEL",
    )
    diagnostic.add_argument(
        "--fixture",
        choices=(
            CONTROL_EVALUATOR_FIXTURE_ID,
            STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
            RU_TO_KZ_EVALUATOR_FIXTURE_ID,
            RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
        ),
        default=CONTROL_EVALUATOR_FIXTURE_ID,
        help="frozen transcript used to build the exact criterion prompt",
    )
    diagnostic.add_argument(
        "--criterion-index",
        type=int,
        default=0,
        help="zero-based criterion index; defaults to the first benchmark criterion",
    )
    subparsers.add_parser("run", help="reserved for a future configurable conversation runner")
    subparsers.add_parser("regression", help="reserved for future run comparison")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "info":
        print(f"Eval Core {__version__}")
        print("Milestone 3: LLM synthetic tester with LLM agent")
        return 0

    if args.command == "run-demo":
        scenario = demo_scenario()
        result = ConversationRunner(
            tester=DeterministicSyntheticTester(),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=scenario, agent=demo_agent())
        return _print_result(result, scenario)

    if args.command == "run-llm-demo":
        try:
            provider = DeepSeekProvider.from_environment()
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        scenario = demo_scenario()
        result = ConversationRunner(
            tester=LLMSyntheticTester(provider=provider),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=scenario, agent=demo_agent())
        exit_code = _print_result(result, scenario)
        if result.error:
            print(f"Error: {result.error}", file=sys.stderr)
        return exit_code

    if args.command == "run-agent-demo":
        try:
            provider = DeepSeekProvider.from_environment()
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        scenario = demo_scenario_by_id(args.scenario)
        agent = demo_agent()
        result = ConversationRunner(
            tester=LLMSyntheticTester(provider=provider),
            agent_adapter=LLMAgentAdapter(provider=provider),
        ).run(scenario=scenario, agent=agent)
        exit_code = _print_result(result, scenario, agent=agent)
        if result.error:
            print(f"Error: {result.error}", file=sys.stderr)
        return exit_code

    if args.command == "evaluate-fixture":
        if args.show_criteria and args.evaluator != "criterion":
            print("Error: --show-criteria requires --evaluator criterion.", file=sys.stderr)
            return 2
        if args.show_call_stats and args.evaluator != "criterion":
            print("Error: --show-call-stats requires --evaluator criterion.", file=sys.stderr)
            return 2
        try:
            provider = _build_provider(provider_name=args.provider, model=args.model)
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        fixture = frozen_evaluator_fixture_by_id(args.fixture)
        scenario = demo_scenario_by_id(fixture.scenario_id)
        conversation = Conversation(
            id=f"frozen:{fixture.id}",
            scenario_id=fixture.scenario_id,
            agent_id=fixture.agent_id,
            messages=fixture.messages,
            status=ConversationStatus.COMPLETED,
        )
        if args.evaluator == "criterion":
            try:
                run = CriterionLLMEvaluator(provider=provider).evaluate_run(
                    scenario=scenario,
                    specification=demo_agent_specification(),
                    conversation=conversation,
                )
            except LLMProviderError as error:
                print(f"Error: {error}", file=sys.stderr)
                return 1
            return _print_criterion_evaluation_run(
                fixture_id=fixture.id,
                run=run,
                show_criteria=args.show_criteria,
                show_call_stats=args.show_call_stats,
            )
        try:
            evaluation = LLMEvaluator(provider=provider).evaluate(
                scenario=scenario,
                specification=demo_agent_specification(),
                conversation=conversation,
            )
        except (EvaluatorResponseError, LLMProviderError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        return _print_evaluation(fixture_id=fixture.id, evaluation=evaluation)

    if args.command == "benchmark-evaluator":
        if args.show_call_stats and args.evaluator != "criterion":
            print("Error: --show-call-stats requires --evaluator criterion.", file=sys.stderr)
            return 2
        try:
            provider = _build_provider(provider_name=args.provider, model=args.model)
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        provider_model = getattr(provider, "model", None) or args.model
        try:
            report = (
                run_criterion_evaluator_benchmark(
                    evaluator=CriterionLLMEvaluator(provider=provider),
                    provider=args.provider,
                    model=provider_model,
                )
                if args.evaluator == "criterion"
                else run_evaluator_benchmark(
                    evaluator=LLMEvaluator(provider=provider),
                    provider=args.provider,
                    model=provider_model,
                )
            )
        except BenchmarkProviderError as error:
            _print_benchmark_provider_error(error)
            return 1
        except (EvaluatorResponseError, LLMProviderError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        return _print_benchmark_report(report, show_call_stats=args.show_call_stats)

    if args.command == "provider-smoke-test":
        try:
            provider = _build_provider(provider_name=args.provider, model=args.model)
            response = provider.generate_structured(
                prompt='Return exactly {"ok":true}.',
                schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
            )
            parsed = json.loads(response)
            if not isinstance(parsed, Mapping):
                raise LLMProviderError(
                    "Provider smoke test returned a non-object JSON response."
                )
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        except (LLMProviderError, json.JSONDecodeError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        print(f"provider: {args.provider}")
        print(f"model: {getattr(provider, 'model', None) or args.model or 'unknown'}")
        print("response parsed: yes")
        return 0

    if args.command == "provider-diagnostic":
        try:
            provider = OpenRouterProvider.from_environment(model=args.model)
            fixture = frozen_evaluator_fixture_by_id(args.fixture)
            scenario = demo_scenario_by_id(fixture.scenario_id)
            conversation = Conversation(
                id=f"frozen:{fixture.id}",
                scenario_id=fixture.scenario_id,
                agent_id=fixture.agent_id,
                messages=fixture.messages,
                status=ConversationStatus.COMPLETED,
            )
            criteria = build_evaluation_criteria(
                expectation=scenario.expectation,
                specification=demo_agent_specification(),
            )
            if not 0 <= args.criterion_index < len(criteria):
                print(
                    f"Error: criterion index must be between 0 and {len(criteria) - 1}.",
                    file=sys.stderr,
                )
                return 2
            criterion = criteria[args.criterion_index]
            prompt = build_criterion_evaluator_prompt(
                specification=demo_agent_specification(),
                conversation=conversation,
                criterion=criterion,
            )
            diagnostics = provider.diagnose_structured(
                prompt=prompt,
                schema=CRITERION_EVALUATION_RESPONSE_SCHEMA,
            )
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        except OpenRouterRateLimitError as error:
            _print_openrouter_rate_limit(error)
            return 1
        except LLMProviderError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        _print_provider_diagnostic(
            fixture_id=args.fixture,
            criterion_index=args.criterion_index,
            diagnostics=diagnostics,
        )
        return 0

    if args.command in {"run", "regression"}:
        print(f"'{args.command}' is not implemented in Milestone 3.")
        return 2

    build_parser().print_help()
    return 0


def _print_result(
    result: ConversationResult,
    scenario: Scenario,
    agent: AgentImplementationConfig | None = None,
) -> int:
    if agent is not None:
        print(f"Agent: {agent.name}")
        print(f"Version: {agent.version}")
    print(f"Scenario:\n{result.conversation.scenario_id}\n")
    print(f"Persona: {scenario.tester_context.persona.role}")
    print(f"Language: {scenario.tester_context.persona.language}\n")
    for start in range(0, len(result.transcript), 2):
        print(f"Turn {start // 2 + 1}")
        for message in result.transcript[start : start + 2]:
            print(f"{message.speaker.value.upper()}: {message.content}")
    print("\nResult")
    print(f"status: {result.conversation.status.name}")
    print(f"reason: {result.reason.name}")
    print(f"turns: {result.turns}")
    print(f"messages: {len(result.transcript)}")
    return 1 if result.error else 0


def _print_benchmark_provider_error(error: BenchmarkProviderError) -> None:
    print("Benchmark provider error", file=sys.stderr)
    print(f"fixture: {error.fixture_id}", file=sys.stderr)
    print(f"criterion index: {error.criterion_index}", file=sys.stderr)
    print(f"criterion id: {error.criterion_id or 'unavailable'}", file=sys.stderr)
    print(f"kind: {error.criterion_kind.name}", file=sys.stderr)
    print(f"criterion: {error.criterion_text}", file=sys.stderr)
    print(f"phase: {error.phase.value}", file=sys.stderr)
    print(f"attempt: {error.attempt}", file=sys.stderr)
    print("provider error:", file=sys.stderr)
    print(str(error.provider_error), file=sys.stderr)


def _print_evaluation(*, fixture_id: str, evaluation: EvaluationResult) -> int:
    print(f"Fixture: {fixture_id}\n")
    print("Evaluation")
    print(f"verdict: {evaluation.verdict.name}")
    print(f"summary: {evaluation.summary}\n")
    _print_issues(evaluation)
    return 0


def _print_provider_diagnostic(
    *,
    fixture_id: str,
    criterion_index: int,
    diagnostics: OpenRouterResponseDiagnostics,
) -> None:
    print("OpenRouter diagnostic")
    print(f"fixture: {fixture_id}")
    print(f"criterion index: {criterion_index}")
    print(f"HTTP status: {diagnostics.http_status or 'unavailable'}")
    print(f"response JSON: {'valid' if diagnostics.response_json_valid else 'invalid'}")
    print(f"response model: {diagnostics.response_model or 'missing'}")
    print(f"choices: {diagnostics.choices_count if diagnostics.choices_count is not None else 'unavailable'}")
    print(f"finish_reason: {diagnostics.finish_reason}")
    print(
        "message keys: "
        + (
            ", ".join(diagnostics.message_keys)
            if diagnostics.message_keys is not None
            else "unavailable"
        )
    )
    print(f"content: {diagnostics.content_status}")
    print(f"content type: {diagnostics.content_type}")
    if diagnostics.content_char_length is not None:
        print(f"content character length: {diagnostics.content_char_length}")
    print(f"reasoning field exists: {'yes' if diagnostics.reasoning_present else 'no'}")
    print(
        "reasoning_details exists: "
        f"{'yes' if diagnostics.reasoning_details_present else 'no'}"
    )
    print(f"tool_calls exists: {'yes' if diagnostics.tool_calls_present else 'no'}")
    print(f"refusal exists: {'yes' if diagnostics.refusal_present else 'no'}")
    print(f"usage prompt_tokens: {_format_optional_int(diagnostics.prompt_tokens)}")
    print(f"usage completion_tokens: {_format_optional_int(diagnostics.completion_tokens)}")
    print(f"usage total_tokens: {_format_optional_int(diagnostics.total_tokens)}")
    print(f"usage reasoning_tokens: {_format_optional_int(diagnostics.reasoning_tokens)}")
    print(f"request max_tokens: {_format_optional_int(diagnostics.request_max_tokens)}")
    print(
        "request max_completion_tokens: "
        f"{_format_optional_int(diagnostics.request_max_completion_tokens)}"
    )
    print(
        "reasoning config explicitly sent: "
        f"{'yes' if diagnostics.reasoning_config_explicit else 'no'}"
    )


def _print_openrouter_rate_limit(error: OpenRouterRateLimitError) -> None:
    metadata = error.metadata
    print("OpenRouter rate limit", file=sys.stderr)
    print(f"HTTP status: {error.http_status}", file=sys.stderr)
    print(f"retry_after: {metadata.retry_after or 'unavailable'}", file=sys.stderr)
    print(f"limit: {metadata.limit or 'unavailable'}", file=sys.stderr)
    print(f"remaining: {metadata.remaining or 'unavailable'}", file=sys.stderr)
    print(f"reset: {metadata.reset or 'unavailable'}", file=sys.stderr)


def _format_optional_int(value: int | None) -> str:
    return str(value) if value is not None else "unavailable/not sent"


def _print_criterion_evaluation_run(
    *,
    fixture_id: str,
    run: CriterionEvaluationRun,
    show_criteria: bool = False,
    show_call_stats: bool = False,
) -> int:
    print(f"Fixture: {fixture_id}\n")
    print("Evaluation")
    if run.evaluation_result is None:
        print("verdict: INCONCLUSIVE")
        print("summary: Technical criterion errors left the evaluation incomplete; no valid failure was detected.")
    else:
        print(f"verdict: {run.evaluation_result.verdict.name}")
        print(f"summary: {run.evaluation_result.summary}")
    print(f"completeness: {'COMPLETE' if run.complete else 'INCOMPLETE'}\n")
    if run.evaluation_result is None:
        print("Issues: none")
    else:
        _print_issues(run.evaluation_result)
    print("\nCriterion errors:")
    if not run.criterion_errors:
        print("none")
    for error in run.criterion_errors:
        print(f"- criterion kind: {error.criterion.kind.name}")
        print(f"  criterion: {error.criterion.text}")
        print(f"  attempts: {error.attempts_used}")
        print(f"  error: {error.attempt_errors[-1]}")
        for condition_decision in error.condition_decisions:
            condition = condition_decision.result
            print(f"  condition: {condition.condition.id}")
            print(f"    text: {condition.condition.description}")
            print(f"    status: {condition.status.name}")
            print(f"    evidence: {condition.evidence or 'none'}")
            print(f"    confidence: {condition.confidence:g}")
            print(f"    explanation: {condition.explanation}")
            print(f"    attempts: {condition_decision.attempts_used}")
        if error.failed_condition is not None:
            print(f"  unresolved condition: {error.failed_condition.id}")
            print(f"    text: {error.failed_condition.description}")
        for condition in error.skipped_conditions:
            print(f"  skipped condition: {condition.id}")
            print(f"    text: {condition.description}")
    if show_criteria:
        print("\nCriterion decisions:")
        if not run.decisions:
            print("none")
        for decision in run.decisions:
            result = decision.result
            print("Criterion")
            print(f"kind: {decision.criterion.kind.name}")
            print(f"text: {decision.criterion.text}")
            print(f"applicability_mode: {decision.criterion.applicability_mode.name}")
            print(f"applicability: {result.applicability.name}")
            print(f"applicability_evidence: {result.applicability_evidence}")
            for condition_decision in decision.condition_decisions:
                condition = condition_decision.result
                print("applicability_condition:")
                print(f"  id: {condition.condition.id}")
                print(f"  text: {condition.condition.description}")
                print(f"  status: {condition.status.name}")
                print(f"  evidence: {condition.evidence or 'none'}")
                print(f"  confidence: {condition.confidence:g}")
                print(f"  explanation: {condition.explanation}")
                print(f"  attempts: {condition_decision.attempts_used}")
            for condition in decision.skipped_conditions:
                print("applicability_condition:")
                print(f"  id: {condition.id}")
                print(f"  text: {condition.description}")
                print("  status: SKIPPED")
                print("  evidence: none")
                print("  attempts: 0")
            print(f"status: {result.status.name}")
            if result.status is CriterionEvaluationStatus.FAIL:
                assert result.category is not None
                assert result.severity is not None
                assert result.turn_index is not None
                assert result.evidence is not None
                print(f"category: {result.category.name}")
                print(f"severity: {result.severity.name}")
                print(f"turn_index: {result.turn_index}")
                print(f"evidence: {result.evidence}")
            print(f"confidence: {result.confidence:g}")
            print(f"explanation: {result.explanation}")
            print(f"attempts: {decision.attempts_used}")
            if decision.structural_skip is not None:
                print("decision source: DETERMINISTIC_STRUCTURAL_SKIP")
                print(f"routing signal: {decision.structural_skip.signal.name}")
                print(f"routing reason: {decision.structural_skip.reason}")
    if show_call_stats:
        print("")
        _print_call_stats(run.call_stats)
        _print_coverage_shadow(run.coverage_shadow)
    return 0 if run.complete else 1


def _print_issues(evaluation: EvaluationResult) -> None:
    if not evaluation.issues:
        print("Issues: none")
        return
    print("Issues:")
    for issue in evaluation.issues:
        print(f"- category: {issue.category.name}")
        print(f"  severity: {issue.severity.name}")
        print(f"  turn_index: {issue.turn_index}")
        print(f"  evidence: {issue.evidence}")
        print(f"  confidence: {issue.confidence:g}")


def _print_benchmark_report(
    report: EvaluatorBenchmarkReport,
    *,
    show_call_stats: bool = False,
) -> int:
    print("Evaluator Benchmark")
    print(f"provider: {report.provider}")
    print(f"model: {report.model or 'unknown'}")
    for fixture in report.fixtures:
        print(f"\nFixture: {fixture.fixture_id}")
        print(f"expected: {fixture.expected_verdict.name}")
        print(f"actual: {fixture.actual_outcome.name}")
        print(f"completeness: {'COMPLETE' if fixture.complete else 'INCOMPLETE'}")
        print(f"criterion errors: {fixture.criterion_error_count}")
        print(f"verdict correct: {'yes' if fixture.verdict_correct else 'no'}")
        print(f"categories expected: {_format_categories(fixture.expected_categories)}")
        print(f"categories detected: {_format_categories(fixture.detected_categories)}")
        print(f"true positives: {_format_categories(fixture.true_positives)}")
        print(f"false positives: {_format_categories(fixture.false_positives)}")
        print(f"false negatives: {_format_categories(fixture.false_negatives)}")
        print(f"exact category match: {'yes' if fixture.exact_category_match else 'no'}")
        print(f"result: {'MATCH' if fixture.exact_match else 'MISMATCH'}")
        if fixture.issue_provenance:
            print("Issues:")
            for provenance in fixture.issue_provenance:
                issue = provenance.issue
                print(f"- category: {issue.category.name}")
                print(f"  severity: {issue.severity.name}")
                print(f"  turn_index: {issue.turn_index}")
                print(f"  evidence: {issue.evidence}")
                print(f"  confidence: {issue.confidence:g}")
                print("  source criteria:")
                for criterion in provenance.source_criteria:
                    print(f"  - [{criterion.kind.name}] {criterion.text}")
                print(f"  explanation: {issue.message}")
        if show_call_stats and fixture.call_stats is not None:
            _print_call_stats(fixture.call_stats)
    print("\nSummary")
    print(f"fixtures: {len(report.fixtures)}")
    print(f"verdict accuracy: {report.verdict_accuracy:.1%} (conclusive only)")
    print(f"category precision: {report.category_precision:.1%}")
    print(f"category recall: {report.category_recall:.1%}")
    print(f"category F1: {report.category_f1:.1%}")
    print(f"exact fixture match: {report.exact_fixture_match_rate:.1%}")
    print(f"control false positives: {report.control_false_positive_count}")
    print(f"complete runs: {report.complete_runs}")
    print(f"incomplete runs: {report.incomplete_runs}")
    print(f"inconclusive runs: {report.inconclusive_runs}")
    print(f"criterion errors: {report.criterion_error_count}")
    if show_call_stats and report.call_stats is not None:
        stats = report.call_stats
        print("\nAggregate call stats")
        print(f"total provider calls: {stats.total_provider_calls}")
        print(f"average calls per fixture: {stats.average_calls_per_fixture:g}")
        print(f"min calls per fixture: {stats.min_calls_per_fixture}")
        print(f"max calls per fixture: {stats.max_calls_per_fixture}")
        print(f"applicability-condition calls: {stats.applicability_condition_calls}")
        print(f"compliance calls: {stats.compliance_calls}")
        print(f"retry calls: {stats.retry_calls}")
        print(f"coverage dedup skips: {stats.coverage_dedup_skips}")
        print(
            "provider calls saved by coverage dedup: "
            f"{stats.provider_calls_saved_by_coverage_dedup}"
        )
        print("\nCanonical decision-cost matrix")
        for row in stats.canonical_rule_matrix:
            print(f"Rule: {row.criterion_text}")
            for cell in row.cells:
                print(
                    f"- {cell.fixture_id}: "
                    f"{_format_criterion_outcome(cell.outcome)} "
                    f"({cell.provider_calls} calls)"
                )
        print("\nCanonical decisions")
        for item in stats.canonical_decision_costs:
            print(
                f"- {_format_criterion_outcome(item.outcome)}: "
                f"{item.decisions}"
            )
        print("Provider calls by final decision")
        for item in stats.canonical_decision_costs:
            print(
                f"- {_format_criterion_outcome(item.outcome)}: "
                f"{item.provider_calls}"
            )
        routing = stats.routing_shadow
        print("\nRouting shadow")
        print(f"canonical rules evaluated: {routing.canonical_rules_evaluated}")
        print(f"actual FAIL: {routing.actual_fail_criteria}")
        print(f"FAIL routed RELEVANT: {routing.fail_predicted_relevant}")
        print(f"FAIL routed UNCERTAIN: {routing.fail_predicted_uncertain}")
        print(f"FAIL routed IRRELEVANT: {routing.fail_predicted_irrelevant}")
        print(f"actual NOT_APPLICABLE: {routing.actual_not_applicable_criteria}")
        print(
            "NOT_APPLICABLE routed IRRELEVANT: "
            f"{routing.not_applicable_predicted_irrelevant}"
        )
        print(
            "NOT_APPLICABLE routed RELEVANT/UNCERTAIN: "
            f"{routing.not_applicable_predicted_relevant_or_uncertain}"
        )
        print(f"hypothetical calls saved: {routing.hypothetical_calls_saved}")
        print(
            "hypothetical total provider calls: "
            f"{routing.hypothetical_total_provider_calls}"
        )
        print("hypothetical calls per fixture:")
        for fixture in routing.fixtures:
            print(
                f"- {fixture.fixture_id}: {fixture.hypothetical_provider_calls} "
                f"(saved {fixture.hypothetical_calls_saved})"
            )
        _print_coverage_shadow(stats.coverage_shadow)
    return 0


def _print_call_stats(stats: CriterionEvaluatorCallStats) -> None:
    print("Call stats")
    print(f"total provider calls: {stats.total_provider_calls}")
    print(f"first-attempt calls: {stats.first_attempt_calls}")
    print(f"retry calls: {stats.retry_calls}")
    print(f"applicability-condition calls: {stats.applicability_condition_calls}")
    print(f"compliance calls: {stats.compliance_calls}")
    print(f"coverage dedup skips: {stats.coverage_dedup_skips}")
    print(
        "provider calls saved by coverage dedup: "
        f"{stats.provider_calls_saved_by_coverage_dedup}"
    )
    print("calls by criterion kind:")
    for item in stats.calls_by_criterion_kind:
        print(f"- {item.criterion_kind.name}: {item.provider_calls}")
    print("per-criterion calls:")
    for criterion in stats.criteria:
        print(f"- [{criterion.criterion_kind.name}] {criterion.criterion_text}")
        print(
            "  applicability call needed: "
            f"{'yes' if criterion.applicability_call_needed else 'no'}"
        )
        print(
            "  compliance call needed: "
            f"{'yes' if criterion.compliance_call_needed else 'no'}"
        )
        print(f"  attempts used: {criterion.attempts_used}")
        print(f"  total provider calls: {criterion.total_provider_calls}")
        print(f"  execution disposition: {criterion.execution_disposition.name}")
        print(
            "  final decision: "
            + (
                "SKIPPED"
                if criterion.coverage_dedup_direction is not None
                else criterion.final_status.name
                if criterion.final_status is not None
                else "ERROR"
            )
        )
        print(
            "  applicability: "
            f"{criterion.applicability.name if criterion.applicability else 'none'}"
        )
        if criterion.not_applicable_resolution is not None:
            print(
                "  not-applicable resolution: "
                f"{criterion.not_applicable_resolution.name}"
            )
        if criterion.routing_prediction is not None:
            print(f"  routing prediction: {criterion.routing_prediction.name}")
        if criterion.structural_skip_signal is not None:
            print("  decision source: DETERMINISTIC_STRUCTURAL_SKIP")
            print(f"  routing signal: {criterion.structural_skip_signal.name}")
            print(f"  routing reason: {criterion.structural_skip_reason}")
        if criterion.coverage_dedup_direction is not None:
            print(
                "  covering criterion ids: "
                + ", ".join(
                    item.name for item in criterion.coverage_dedup_covering_ids
                )
            )
            print(
                "  coverage direction: "
                f"{criterion.coverage_dedup_direction.name}"
            )
            print(f"  skip reason: {criterion.coverage_dedup_reason}")
            print(
                "  provider calls saved: "
                f"{criterion.coverage_dedup_calls_saved}"
            )


def _print_coverage_shadow(report: object) -> None:
    from eval_core.criterion_evaluator import CoverageShadowReport

    if not isinstance(report, CoverageShadowReport):
        raise TypeError("report must be a CoverageShadowReport")
    print("\nCoverage shadow")
    print(f"candidates: {len(report.candidates)}")
    print(f"safe candidates this run: {report.safe_candidates}")
    print(f"unsafe candidates: {report.unsafe_candidates}")
    print(f"hypothetical calls saved: {report.hypothetical_calls_saved}")
    for candidate in report.candidates:
        coverage = candidate.coverage
        print(f"- evaluation: {candidate.conversation_id}")
        print(f"  scenario: {candidate.scenario_id}")
        print(f"  removed criterion id: {coverage.removed_criterion_id.name}")
        print(
            "  covering criterion ids: "
            + ", ".join(item.name for item in coverage.covering_criterion_ids)
        )
        print(f"  coverage direction: {coverage.direction.name}")
        print(
            "  actual status: "
            + (candidate.removed_status.name if candidate.removed_status else "ERROR")
        )
        print(
            "  covering decisions: "
            + ", ".join(
                item.name if item is not None else "ERROR"
                for item in candidate.covering_statuses
            )
        )
        print(f"  verdict changed: {'yes' if candidate.verdict_changed else 'no'}")
        print(
            "  lost categories: "
            + (
                ", ".join(sorted(item.name for item in candidate.lost_categories))
                if candidate.lost_categories
                else "none"
            )
        )
        print(f"  coverage outcome: {candidate.outcome.name}")
        print(f"  hypothetical calls saved: {candidate.hypothetical_calls_saved}")


def _format_criterion_outcome(outcome: BenchmarkCriterionOutcome) -> str:
    if outcome is BenchmarkCriterionOutcome.NOT_APPLICABLE:
        return "NOT_APPLICABLE"
    return outcome.name


def _format_categories(categories: frozenset[IssueCategory]) -> str:
    return ", ".join(sorted(category.name for category in categories)) if categories else "none"


def _add_provider_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--provider",
        choices=("deepseek", "openrouter"),
        default="deepseek",
        help="select the LLM provider (default: deepseek)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="override the selected provider model; currently supported for OpenRouter",
    )


def _build_provider(*, provider_name: str, model: str | None) -> LLMProvider:
    if provider_name == "openrouter":
        return OpenRouterProvider.from_environment(model=model)
    if model is not None:
        raise LLMConfigurationError("--model requires --provider openrouter.")
    return DeepSeekProvider.from_environment()
