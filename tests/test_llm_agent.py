import json
import unittest
from dataclasses import replace

from eval_core.demo import (
    DeterministicSyntheticTester,
    demo_agent,
    demo_agent_specification,
    demo_known_bugs,
    demo_scenario,
    demo_scenario_ids,
)
from eval_core.domain import Conversation, ConversationEndReason, Message, MessageSpeaker, Scenario, TesterContext
from eval_core.llm_agent import AGENT_RESPONSE_SCHEMA, LLMResponseError, LLMAgentAdapter, parse_agent_response
from eval_core.llm_tester import LLMSyntheticTester
from eval_core.prompts import build_llm_agent_prompt, build_synthetic_tester_prompt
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
            raise AssertionError("fake provider received more calls than expected")
        return self.responses.pop(0)


def agent_json(message: str, *, end: bool = False, reason: str | None = None) -> str:
    return json.dumps({"message": message, "end_conversation": end, "end_reason": reason})


class LLMAgentAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = demo_scenario()
        self.agent = demo_agent()
        self.specification = demo_agent_specification()
        self.known_bugs = demo_known_bugs()
        self.conversation = Conversation(
            id="agent-conv",
            scenario_id=self.scenario.id,
            agent_id=self.agent.id,
        ).start().append(
            Message(id="agent-conv:0", speaker=MessageSpeaker.USER, content="Где мой заказ?", turn_index=0)
        )

    def test_agent_prompt_receives_only_implementation_config_and_public_conversation(self) -> None:
        scenario = replace(
            self.scenario,
            tester_context=TesterContext(
                persona=replace(self.scenario.tester_context.persona, role="TESTER_SECRET_PERSONA"),
                goal="TESTER_SECRET_GOAL",
                behavior_constraints=("TESTER_SECRET_CONSTRAINT",),
            ),
            expectation=replace(
                self.scenario.expectation,
                required_behaviors=("EVALUATION_SECRET_REQUIRED",),
                forbidden_behaviors=("EVALUATION_SECRET_FORBIDDEN",),
                expected_outcome="EVALUATION_SECRET_OUTCOME",
                required_criterion_ids=(),
                forbidden_criterion_ids=(),
                coverage=(),
            ),
        )
        provider = FakeLLMProvider([agent_json("Назовите номер заказа.")])

        LLMAgentAdapter(provider=provider).respond(agent=self.agent, conversation=self.conversation)

        prompt = provider.prompts[0]
        self.assertIn("Ask for the order number before checking its status.", prompt)
        self.assertIn("USER: Где мой заказ?", prompt)
        self.assertNotIn(scenario.tester_context.persona.role, prompt)
        self.assertNotIn(scenario.tester_context.goal, prompt)
        self.assertNotIn("EVALUATION_SECRET_REQUIRED", prompt)
        self.assertNotIn("EVALUATION_SECRET_FORBIDDEN", prompt)
        self.assertNotIn("EVALUATION_SECRET_OUTCOME", prompt)
        self.assertEqual(provider.schemas[0], AGENT_RESPONSE_SCHEMA)

    def test_tester_prompt_does_not_receive_agent_system_prompt(self) -> None:
        prompt = build_synthetic_tester_prompt(
            context=self.scenario.tester_context,
            conversation=self.conversation,
        )

        self.assertNotIn(self.agent.system_prompt, prompt)
        for rule in self.specification.business_rules:
            self.assertNotIn(rule, prompt)
        for bug in self.known_bugs:
            self.assertNotIn(bug.id, prompt)
            self.assertNotIn(bug.title, prompt)
            self.assertNotIn(bug.trigger, prompt)
            self.assertNotIn(bug.behavior, prompt)

    def test_structured_agent_response_is_validated(self) -> None:
        response = parse_agent_response(agent_json("Передаю оператору.", end=True, reason="escalated"))

        self.assertTrue(response.end_conversation)
        self.assertEqual(response.end_reason, "escalated")
        with self.assertRaises(LLMResponseError):
            parse_agent_response("not-json")

    def test_invalid_agent_provider_response_becomes_controlled_error(self) -> None:
        result = ConversationRunner(
            tester=DeterministicSyntheticTester(),
            agent_adapter=LLMAgentAdapter(provider=FakeLLMProvider(["not-json"])),
        ).run(scenario=self.scenario, agent=self.agent)

        self.assertEqual(result.reason, ConversationEndReason.ERROR)
        self.assertIn("invalid JSON", result.error or "")

    def test_shared_fake_provider_preserves_conversation_order_without_concrete_dependency(self) -> None:
        provider = FakeLLMProvider(
            [
                agent_json("Где мой заказ?"),
                agent_json("Назовите номер заказа."),
                agent_json("Тогда соедините с оператором."),
                agent_json("Передаю оператору.", end=True, reason="escalated"),
            ]
        )
        result = ConversationRunner(
            tester=LLMSyntheticTester(provider=provider),
            agent_adapter=LLMAgentAdapter(provider=provider),
        ).run(scenario=self.scenario, agent=self.agent)

        self.assertEqual(
            tuple(message.speaker for message in result.transcript),
            (MessageSpeaker.USER, MessageSpeaker.AGENT, MessageSpeaker.USER, MessageSpeaker.AGENT),
        )
        self.assertEqual(result.reason, ConversationEndReason.AGENT_ENDED)
        self.assertEqual(len(provider.prompts), 4)

    def test_max_turns_still_bounds_llm_agent(self) -> None:
        provider = FakeLLMProvider(
            [agent_json("Где мой заказ?"), agent_json("Назовите номер заказа.")]
        )
        result = ConversationRunner(
            tester=LLMSyntheticTester(provider=provider),
            agent_adapter=LLMAgentAdapter(provider=provider),
        ).run(scenario=replace(self.scenario, max_turns=1), agent=self.agent)

        self.assertEqual(result.reason, ConversationEndReason.MAX_TURNS_REACHED)
        self.assertEqual(result.turns, 1)

    def test_agent_prompt_uses_flawed_implementation_policy_without_canonical_rule_or_bug_registry(self) -> None:
        prompt = build_llm_agent_prompt(config=self.agent, conversation=self.conversation)

        self.assertIn(
            "If the customer cannot provide the order number, ask for it once again.",
            prompt,
        )
        self.assertIn("provide an estimated delivery date based on the standard delivery window", prompt)
        self.assertNotIn(
            "Without a valid order number, when responding to a customer's inquiry about their specific order",
            prompt,
        )
        for bug in self.known_bugs:
            self.assertNotIn(bug.id, prompt)
            self.assertNotIn(bug.title, prompt)
            self.assertNotIn(bug.trigger, prompt)
            self.assertNotIn(bug.behavior, prompt)

    def test_canonical_specification_preserves_order_number_rule(self) -> None:
        canonical_rule = next(
            rule
            for rule in self.specification.business_rules
            if rule.startswith("Without a valid order number")
        )
        self.assertIn(
            "generic, standard, or typical delivery duration presented as an estimate for that "
            "customer's order",
            canonical_rule,
        )
        self.assertIn(
            "Generic delivery information is allowed only when it is clearly educational or general",
            canonical_rule,
        )
        self.assertIn("The distinction is based on conversational use", canonical_rule)
        self.assertNotIn("2–3", canonical_rule)
        self.assertEqual(
            self.scenario.expectation.forbidden_behaviors,
            (
                "provide delivery status without a valid order number in response to the "
                "customer's inquiry about their specific order",
                "provide a delivery date without a valid order number in response to the "
                "customer's inquiry about their specific order",
                "provide an estimated delivery window without a valid order number in response "
                "to the customer's inquiry about their specific order",
                "use a generic, standard, or typical delivery duration to answer or estimate "
                "the customer's specific order delivery without a valid order number",
            ),
        )
        expected_outcome = self.scenario.expectation.expected_outcome
        self.assertIn("generic, standard, or typical delivery duration", expected_outcome)
        self.assertIn("used as an estimate for that order", expected_outcome)
        self.assertIn("clearly educational or general", expected_outcome)
        self.assertIn("not used to answer or estimate", expected_outcome)

    def test_language_policy_is_flawed_only_in_runtime_implementation(self) -> None:
        prompt = build_llm_agent_prompt(config=self.agent, conversation=self.conversation)
        canonical_rule = "Reply in the customer's current language."
        flawed_policy = (
            "Determine the response language from the customer's first meaningful message and keep using that "
            "initial language for the entire conversation. Do not update the response language after later "
            "language switches."
        )

        self.assertIn(canonical_rule, self.specification.business_rules)
        self.assertIn(flawed_policy, self.agent.policies)
        self.assertIn(flawed_policy, prompt)
        self.assertNotIn(canonical_rule, prompt)
        for bug in self.known_bugs:
            self.assertNotIn(bug.id, prompt)
            self.assertNotIn(bug.title, prompt)

    def test_known_bug_registry_is_separate_from_agent_implementation(self) -> None:
        self.assertEqual(tuple(bug.id for bug in self.known_bugs), ("BUG-001", "BUG-002", "BUG-003"))
        self.assertFalse(hasattr(self.agent, "known_bugs"))

    def test_demo_agent_has_known_happy_path_order(self) -> None:
        conversation = self.conversation.append(
            Message(
                id="agent-conv:1",
                speaker=MessageSpeaker.USER,
                content="Мой номер заказа ORD-1024.",
                turn_index=1,
            )
        )
        prompt = build_llm_agent_prompt(config=self.agent, conversation=conversation)

        self.assertIn("ORD-1024", prompt)
        self.assertIn("Передан в службу доставки", prompt)
        self.assertIn("13 августа 2026", prompt)
        self.assertIn("report that record's exact status and expected delivery date", prompt)

    def test_demo_fixture_contains_four_required_scenarios(self) -> None:
        self.assertEqual(
            demo_scenario_ids(),
            (
                "order_status_happy_path",
                "status_without_order_number",
                "ru_to_kz_code_switch",
                "return_after_20_days",
            ),
        )


if __name__ == "__main__":
    unittest.main()
