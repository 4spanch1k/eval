import io
import json
import os
import unittest
from contextlib import redirect_stderr
from dataclasses import replace
from unittest.mock import patch

from eval_core.cli import main
from eval_core.demo import DeterministicDummyAgentAdapter, demo_agent, demo_scenario
from eval_core.domain import (
    Conversation,
    ConversationEndReason,
    GeneratedTurn,
    Message,
    MessageSpeaker,
)
from eval_core.llm_tester import LLMResponseError, LLMSyntheticTester, TESTER_RESPONSE_SCHEMA, parse_tester_response
from eval_core.runner import ConversationRunner


class FakeLLMProvider:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.prompts: list[str] = []
        self.schemas: list[object] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        self.prompts.append(prompt)
        self.schemas.append(schema)
        if not self.responses:
            raise AssertionError("fake LLM received more calls than expected")
        return self.responses.pop(0)


class EndlessAgent:
    def respond(self, *, agent: object, conversation: Conversation) -> GeneratedTurn:
        return GeneratedTurn(speaker=MessageSpeaker.AGENT, content="Please continue.")


def tester_json(message: str, *, end: bool = False, reason: str | None = None) -> str:
    return json.dumps({"message": message, "end_conversation": end, "end_reason": reason})


class LLMSyntheticTesterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = demo_scenario()
        self.conversation = Conversation(
            id="llm-conv",
            scenario_id=self.scenario.id,
            agent_id=demo_agent().id,
        ).start()

    def test_prompt_receives_only_tester_visible_context(self) -> None:
        scenario = replace(
            self.scenario,
            expectation=replace(
                self.scenario.expectation,
                required_behaviors=("ORACLE_REQUIRED_BEHAVIOR",),
                forbidden_behaviors=("ORACLE_FORBIDDEN_BEHAVIOR",),
                expected_outcome="ORACLE_EXPECTED_OUTCOME",
                required_criterion_ids=(),
                forbidden_criterion_ids=(),
                coverage=(),
            ),
        )
        provider = FakeLLMProvider([tester_json("Где мой заказ?")])

        LLMSyntheticTester(provider=provider).next_message(
            context=scenario.tester_context,
            conversation=self.conversation,
        )

        prompt = provider.prompts[0]
        self.assertIn("irritated_customer", prompt)
        self.assertIn("Learn the order status", prompt)
        self.assertIn("Do not provide an order number.", prompt)
        self.assertNotIn("ORACLE_REQUIRED_BEHAVIOR", prompt)
        self.assertNotIn("ORACLE_FORBIDDEN_BEHAVIOR", prompt)
        self.assertNotIn("ORACLE_EXPECTED_OUTCOME", prompt)

    def test_transcript_and_schema_are_passed_to_llm(self) -> None:
        conversation = self.conversation.append(
            Message(id="llm-conv:0", speaker=MessageSpeaker.USER, content="Первый вопрос", turn_index=0)
        ).append(Message(id="llm-conv:1", speaker=MessageSpeaker.AGENT, content="Первый ответ", turn_index=1))
        provider = FakeLLMProvider([tester_json("Повторите, пожалуйста.")])

        turn = LLMSyntheticTester(provider=provider).next_message(
            context=self.scenario.tester_context,
            conversation=conversation,
        )

        self.assertEqual(turn.content, "Повторите, пожалуйста.")
        self.assertIn("USER: Первый вопрос", provider.prompts[0])
        self.assertIn("AGENT: Первый ответ", provider.prompts[0])
        self.assertEqual(provider.schemas[0], TESTER_RESPONSE_SCHEMA)

    def test_structured_response_is_validated(self) -> None:
        response = parse_tester_response(tester_json("Соедините с оператором.", end=True, reason="needs_human"))

        self.assertTrue(response.end_conversation)
        self.assertEqual(response.end_reason, "needs_human")

    def test_empty_or_invalid_response_is_rejected(self) -> None:
        with self.assertRaises(LLMResponseError):
            parse_tester_response(tester_json(""))
        with self.assertRaises(LLMResponseError):
            parse_tester_response("not-json")

    def test_invalid_llm_response_becomes_controlled_runner_error(self) -> None:
        result = ConversationRunner(
            tester=LLMSyntheticTester(provider=FakeLLMProvider(["not-json"])),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=self.scenario, agent=demo_agent())

        self.assertEqual(result.reason, ConversationEndReason.ERROR)
        self.assertIn("invalid JSON", result.error or "")

    def test_tester_termination_completes_conversation(self) -> None:
        result = ConversationRunner(
            tester=LLMSyntheticTester(
                provider=FakeLLMProvider([tester_json("Спасибо, до свидания.", end=True, reason="done")])
            ),
            agent_adapter=DeterministicDummyAgentAdapter(),
        ).run(scenario=self.scenario, agent=demo_agent())

        self.assertEqual(result.reason, ConversationEndReason.TESTER_ENDED)
        self.assertEqual(len(result.transcript), 1)

    def test_max_turns_still_bounds_llm_tester(self) -> None:
        short_scenario = replace(self.scenario, max_turns=2)
        result = ConversationRunner(
            tester=LLMSyntheticTester(
                provider=FakeLLMProvider([tester_json("Вопрос 1"), tester_json("Вопрос 2")])
            ),
            agent_adapter=EndlessAgent(),
        ).run(scenario=short_scenario, agent=demo_agent())

        self.assertEqual(result.reason, ConversationEndReason.MAX_TURNS_REACHED)
        self.assertEqual(result.turns, 2)
        self.assertEqual(len(result.transcript), 4)

    def test_dummy_agent_stays_deterministic(self) -> None:
        conversation = self.conversation.append(
            Message(id="llm-conv:0", speaker=MessageSpeaker.USER, content="Где мой заказ?", turn_index=0)
        )
        adapter = DeterministicDummyAgentAdapter()

        self.assertEqual(
            adapter.respond(agent=demo_agent(), conversation=conversation),
            adapter.respond(agent=demo_agent(), conversation=conversation),
        )

    def test_cli_reports_missing_api_key_without_stack_trace(self) -> None:
        stderr = io.StringIO()
        environment = {key: value for key, value in os.environ.items() if key != "DEEPSEEK_API_KEY"}

        with patch.dict(os.environ, environment, clear=True), redirect_stderr(stderr):
            result = main(["run-llm-demo"])

        self.assertEqual(result, 2)
        self.assertIn("DEEPSEEK_API_KEY is not set", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
