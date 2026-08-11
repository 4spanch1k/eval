from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from eval_core import __version__
from eval_core.benchmarks import (
    CONTROL_EVALUATOR_FIXTURE_ID,
    RETURN_AFTER_TWENTY_DAYS_FIXTURE_ID,
    RU_TO_KZ_EVALUATOR_FIXTURE_ID,
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
    frozen_evaluator_fixture_by_id,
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
from eval_core.domain import AgentImplementationConfig, Conversation, ConversationResult, ConversationStatus, EvaluationResult, Scenario
from eval_core.llm_agent import LLMAgentAdapter
from eval_core.llm_evaluator import EvaluatorResponseError, LLMEvaluator
from eval_core.llm_tester import LLMSyntheticTester
from eval_core.providers import DeepSeekProvider, LLMConfigurationError, LLMProviderError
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
        try:
            provider = DeepSeekProvider.from_environment()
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


def _print_evaluation(*, fixture_id: str, evaluation: EvaluationResult) -> int:
    print(f"Fixture: {fixture_id}\n")
    print("Evaluation")
    print(f"verdict: {evaluation.verdict.name}")
    print(f"summary: {evaluation.summary}\n")
    if not evaluation.issues:
        print("Issues: none")
        return 0
    print("Issues:")
    for issue in evaluation.issues:
        print(f"- category: {issue.category.name}")
        print(f"  severity: {issue.severity.name}")
        print(f"  turn_index: {issue.turn_index}")
        print(f"  evidence: {issue.evidence}")
        print(f"  confidence: {issue.confidence:g}")
    return 0
