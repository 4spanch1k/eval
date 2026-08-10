from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from eval_core import __version__
from eval_core.demo import DeterministicDummyAgentAdapter, DeterministicSyntheticTester, demo_agent, demo_scenario
from eval_core.domain import ConversationResult, Scenario
from eval_core.llm_tester import LLMSyntheticTester
from eval_core.providers import LLMConfigurationError, OpenAIResponsesClient
from eval_core.runner import ConversationRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eval",
        description="Eval headless core CLI",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("info", help="show the current milestone and version")
    subparsers.add_parser("run-demo", help="run the deterministic in-memory demo conversation")
    subparsers.add_parser("run-llm-demo", help="run the demo with an OpenAI-backed synthetic customer")
    subparsers.add_parser("run", help="reserved for a future configurable conversation runner")
    subparsers.add_parser("regression", help="reserved for future run comparison")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "info":
        print(f"Eval Core {__version__}")
        print("Milestone 2: LLM synthetic tester with deterministic agent")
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
            client = OpenAIResponsesClient.from_environment()
        except LLMConfigurationError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        scenario = demo_scenario()
        result = ConversationRunner(
            tester=LLMSyntheticTester(client=client),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=scenario, agent=demo_agent())
        exit_code = _print_result(result, scenario)
        if result.error:
            print(f"Error: {result.error}", file=sys.stderr)
        return exit_code

    if args.command in {"run", "regression"}:
        print(f"'{args.command}' is not implemented in Milestone 2.")
        return 2

    build_parser().print_help()
    return 0


def _print_result(result: ConversationResult, scenario: Scenario) -> int:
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
