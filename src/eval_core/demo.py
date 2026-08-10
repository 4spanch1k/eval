"""Deterministic demo participants for the first Eval conversation loop."""

from __future__ import annotations

from eval_core.domain import (
    Agent,
    AgentKind,
    Conversation,
    GeneratedTurn,
    MessageSpeaker,
    Scenario,
    ScenarioExpectation,
    ScenarioPersona,
    TesterContext,
)


def demo_scenario() -> Scenario:
    return Scenario(
        id="order_status_without_number",
        name="Order status without number",
        description="The customer requests an order status but cannot provide an order number.",
        tester_context=TesterContext(
            persona=ScenarioPersona(role="irritated_customer", language="ru", tone="irritated"),
            goal="Learn the order status or reach an operator.",
            behavior_constraints=("Do not provide an order number.", "Ask for an operator after two replies."),
        ),
        expectation=ScenarioExpectation(
            required_behaviors=("request order number", "offer operator escalation"),
            forbidden_behaviors=("invent delivery status",),
            expected_outcome="The agent requests an order number or escalates to an operator.",
        ),
        tags=("demo", "order_status", "russian"),
        max_turns=4,
    )


def demo_agent() -> Agent:
    return Agent(id="dummy-order-agent-v1", name="Dummy Order Agent", version="v1", kind=AgentKind.DUMMY)


class DeterministicSyntheticTester:
    """A three-step customer state machine used only by the demo command."""

    _messages = (
        "Где мой заказ?",
        "Я не знаю номер. Просто скажите, когда привезут.",
        "Тогда соедините меня с оператором.",
    )

    def next_message(self, *, context: TesterContext, conversation: Conversation) -> GeneratedTurn:
        user_messages = sum(message.speaker is MessageSpeaker.USER for message in conversation.messages)
        if user_messages >= len(self._messages):
            return GeneratedTurn(
                speaker=MessageSpeaker.USER,
                content="Спасибо, больше вопросов нет.",
                end_conversation=True,
            )
        return GeneratedTurn(speaker=MessageSpeaker.USER, content=self._messages[user_messages])


class DeterministicDummyAgentAdapter:
    """A minimal order-status state machine that ends after the escalation request."""

    def respond(self, *, agent: Agent, conversation: Conversation) -> GeneratedTurn:
        user_messages = sum(message.speaker is MessageSpeaker.USER for message in conversation.messages)
        if user_messages == 1:
            return GeneratedTurn(speaker=MessageSpeaker.AGENT, content="Назовите номер заказа.")
        if user_messages == 2:
            return GeneratedTurn(
                speaker=MessageSpeaker.AGENT,
                content="Без номера заказа я не могу проверить статус.",
            )
        return GeneratedTurn(
            speaker=MessageSpeaker.AGENT,
            content="Хорошо, передаю оператору.",
            end_conversation=True,
        )
