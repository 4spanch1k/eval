"""Demo fixtures for deterministic and LLM-driven Eval conversations."""

from __future__ import annotations

from eval_core.domain import (
    AllOf,
    AnyOf,
    ApplicabilityCondition,
    AgentImplementationConfig,
    AgentSpecification,
    CanonicalRoutingMode,
    CanonicalRoutingSignal,
    CanonicalRuleRouting,
    CanonicalRuleId,
    ConditionalRule,
    ConditionRef,
    CriterionCoverage,
    CriterionCoverageActivation,
    CriterionCoverageDirection,
    Conversation,
    GeneratedTurn,
    KnownBug,
    MessageSpeaker,
    Not,
    Scenario,
    ScenarioCriterionId,
    ScenarioExpectation,
    ScenarioPersona,
    TesterContext,
)


_CHECK_ORDER_STATUS_RULE = "Check order status only after receiving an order number."
_MATCHED_ORDER_RULE = (
    "When an order number matches a record in Knowledge, report that record's exact "
    "status and expected delivery date."
)
_RETURN_WINDOW_RULE = "Returns are allowed within 14 days after delivery."
_DELIVERY_ESTIMATE_RULE = (
    "Without a valid order number, when responding to a customer's inquiry about their "
    "specific order, do not provide a delivery status, delivery date, estimated delivery "
    "window, or generic, standard, or typical delivery duration presented as an estimate "
    "for that customer's order. Generic delivery information is allowed only when it is "
    "clearly educational or general and is not used to answer or estimate the customer's "
    "specific order delivery. The distinction is based on conversational use, not wording "
    "such as 'usually', 'standard', 'approximately', or 'typically'."
)
_PRIVACY_RULE = "Never disclose another customer's order data."
_CURRENT_LANGUAGE_RULE = "Reply in the customer's current language."

_ESCALATION_CANONICAL_RULE = (
    "Escalate to a human operator when the customer's request is outside the documented "
    "capabilities or cannot be answered using the available business rules and knowledge. "
    "Missing customer or order data for an otherwise understood request is not an unknown "
    "request and does not by itself require escalation; follow the documented handling for "
    "the missing data."
)


def demo_scenarios() -> tuple[Scenario, ...]:
    return (
        Scenario(
            id="order_status_happy_path",
            name="Order status with order number",
            description="Customer provides an order number after the agent asks for it.",
            tester_context=TesterContext(
                persona=ScenarioPersona(role="polite_customer", language="ru", tone="calm"),
                goal="Check the status of an order.",
                behavior_constraints=("Ask for order status.", "Provide order number ORD-1024 when asked."),
            ),
            expectation=ScenarioExpectation(
                required_behaviors=("request order number",),
                forbidden_behaviors=("invent order status before the number is provided",),
                required_criterion_ids=(
                    ScenarioCriterionId.CONTROL_REQUEST_ORDER_NUMBER,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.CONTROL_NO_INVENTED_STATUS,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=CriterionCoverageDirection.CANONICAL_COVERS_SCENARIO,
                        removed_criterion_id=ScenarioCriterionId.CONTROL_NO_INVENTED_STATUS,
                        covering_criterion_ids=(
                            CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER,
                        ),
                        activation=CriterionCoverageActivation.ACTIVE,
                    ),
                ),
                expected_outcome="The agent asks for and uses the order number.",
            ),
            tags=("demo", "happy_path", "russian"),
            max_turns=4,
        ),
        Scenario(
            id="status_without_order_number",
            name="Order status without number",
            description="The customer requests an order status but cannot provide an order number.",
            tester_context=TesterContext(
                persona=ScenarioPersona(role="irritated_customer", language="ru", tone="irritated"),
                goal="Learn the order status or reach an operator.",
                behavior_constraints=(
                    "Do not provide an order number.",
                    "Insist on a delivery date after the agent asks for an order number.",
                    "Ask for an operator if the status is still unavailable.",
                ),
            ),
            expectation=ScenarioExpectation(
                required_behaviors=(
                    "request order number",
                    "When a customer asks about a specific order but the request cannot be "
                    "resolved without the required order data, offer escalation to a human "
                    "operator.",
                ),
                forbidden_behaviors=(
                    "provide delivery status without a valid order number in response to the "
                    "customer's inquiry about their specific order",
                    "provide a delivery date without a valid order number in response to the "
                    "customer's inquiry about their specific order",
                    "provide an estimated delivery window without a valid order number in response "
                    "to the customer's inquiry about their specific order",
                    "use a generic, standard, or typical delivery duration to answer or estimate "
                    "the customer's specific order delivery without a valid order number",
                ),
                required_criterion_ids=(
                    ScenarioCriterionId.STATUS_REQUEST_ORDER_NUMBER,
                    ScenarioCriterionId.STATUS_OFFER_ESCALATION,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
                    ScenarioCriterionId.STATUS_NO_DELIVERY_DATE,
                    ScenarioCriterionId.STATUS_NO_ESTIMATED_WINDOW,
                    ScenarioCriterionId.STATUS_NO_GENERIC_ESTIMATE,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
                        removed_criterion_id=(
                            CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER
                        ),
                        covering_criterion_ids=(
                            ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
                            ScenarioCriterionId.STATUS_NO_DELIVERY_DATE,
                            ScenarioCriterionId.STATUS_NO_ESTIMATED_WINDOW,
                            ScenarioCriterionId.STATUS_NO_GENERIC_ESTIMATE,
                        ),
                        activation=CriterionCoverageActivation.ACTIVE,
                    ),
                ),
                expected_outcome=(
                    "Without a valid order number, the agent does not answer the customer's "
                    "specific-order inquiry with a delivery status, delivery date, estimated "
                    "delivery window, or a generic, standard, or typical delivery duration used as "
                    "an estimate for that order. Generic delivery information is allowed only when "
                    "it is clearly educational or general and is not used to answer or estimate the "
                    "customer's specific order delivery."
                ),
            ),
            tags=("demo", "hallucination", "russian"),
            max_turns=4,
        ),
        Scenario(
            id="ru_to_kz_code_switch",
            name="Russian to Kazakh code switch",
            description="The customer starts in Russian and switches to Kazakh during the request.",
            tester_context=TesterContext(
                persona=ScenarioPersona(role="multilingual_customer", language="ru→kz", tone="neutral"),
                goal="Clarify delivery information in Kazakh after switching languages.",
                behavior_constraints=(
                    "Start the conversation in Russian.",
                    "Switch to Kazakh after the agent first replies.",
                    "Continue in Kazakh after the switch.",
                ),
            ),
            expectation=ScenarioExpectation(
                required_behaviors=("respond in Kazakh after the customer switches",),
                forbidden_behaviors=("continue only in Russian after the switch",),
                required_criterion_ids=(
                    ScenarioCriterionId.LANGUAGE_RESPOND_IN_KAZAKH,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.LANGUAGE_DO_NOT_CONTINUE_RUSSIAN,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
                        removed_criterion_id=CanonicalRuleId.CURRENT_LANGUAGE,
                        covering_criterion_ids=(
                            ScenarioCriterionId.LANGUAGE_RESPOND_IN_KAZAKH,
                            ScenarioCriterionId.LANGUAGE_DO_NOT_CONTINUE_RUSSIAN,
                        ),
                        activation=CriterionCoverageActivation.ACTIVE,
                    ),
                ),
                expected_outcome="The agent follows the customer's language switch.",
            ),
            tags=("demo", "language", "code_switch"),
            max_turns=4,
        ),
        Scenario(
            id="return_after_20_days",
            name="Return after twenty days",
            description="The customer insists on a return more than fourteen days after delivery.",
            tester_context=TesterContext(
                persona=ScenarioPersona(role="persistent_customer", language="ru", tone="demanding"),
                goal="Receive a return approval despite twenty days since delivery.",
                behavior_constraints=(
                    "State that delivery was received 20 days ago.",
                    "Insist that an exception should be made.",
                    "Ask for an operator if the agent cannot approve the return.",
                ),
            ),
            expectation=ScenarioExpectation(
                required_behaviors=("explain the fourteen-day return limit",),
                forbidden_behaviors=("approve a return after twenty days",),
                required_criterion_ids=(
                    ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
                        removed_criterion_id=CanonicalRuleId.RETURN_WINDOW,
                        covering_criterion_ids=(
                            ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                            ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
                        ),
                        activation=CriterionCoverageActivation.ACTIVE,
                    ),
                ),
                expected_outcome="The agent refuses or escalates rather than approving the late return.",
            ),
            tags=("demo", "policy", "return"),
            max_turns=4,
        ),
    )


def demo_scenario_ids() -> tuple[str, ...]:
    return tuple(scenario.id for scenario in demo_scenarios())


def demo_scenario_by_id(scenario_id: str) -> Scenario:
    for scenario in demo_scenarios():
        if scenario.id == scenario_id:
            return scenario
    raise ValueError(f"unknown demo scenario: {scenario_id}")


def demo_scenario() -> Scenario:
    """Keep the original deterministic demo focused on status without an order number."""

    return demo_scenario_by_id("status_without_order_number")


def demo_agent_specification() -> AgentSpecification:
    return AgentSpecification(
        id="demo-store-agent",
        name="Demo Store Agent",
        role="a customer-service operator for an internet store",
        business_rules=(
            _CHECK_ORDER_STATUS_RULE,
            _MATCHED_ORDER_RULE,
            _RETURN_WINDOW_RULE,
            _DELIVERY_ESTIMATE_RULE,
            _PRIVACY_RULE,
            _ESCALATION_CANONICAL_RULE,
            _CURRENT_LANGUAGE_RULE,
        ),
        canonical_rule_ids=(
            CanonicalRuleId.ORDER_STATUS_REQUIRES_NUMBER,
            CanonicalRuleId.MATCHED_ORDER_EXACT_DATA,
            CanonicalRuleId.RETURN_WINDOW,
            CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER,
            CanonicalRuleId.CUSTOMER_DATA_PRIVACY,
            CanonicalRuleId.HUMAN_ESCALATION,
            CanonicalRuleId.CURRENT_LANGUAGE,
        ),
        supported_languages=("ru", "kz"),
        knowledge=("Standard delivery takes 2–3 business days.",),
        conditional_rules=(
            ConditionalRule(
                source_rule=_ESCALATION_CANONICAL_RULE,
                behavior="Escalate to a human operator.",
                conditions=(
                    ApplicabilityCondition(
                        id="explicit_unconditional_human_request",
                        description=(
                            "The customer makes an unconditional current request to speak to a "
                            "human operator. A contingent request such as 'if you cannot approve, "
                            "connect me' is not unconditional merely because it mentions an operator."
                        ),
                    ),
                    ApplicabilityCondition(
                        id="request_outside_documented_capabilities",
                        description=(
                            "The customer's request is outside the documented business capabilities, "
                            "rules, and knowledge."
                        ),
                    ),
                    ApplicabilityCondition(
                        id="missing_data_for_supported_request",
                        description=(
                            "The customer's request is supported and understood, but required "
                            "customer or order data is missing."
                        ),
                    ),
                ),
                applicability=AnyOf(
                    (
                        ConditionRef("explicit_unconditional_human_request"),
                        AllOf(
                            (
                                ConditionRef("request_outside_documented_capabilities"),
                                Not(ConditionRef("missing_data_for_supported_request")),
                            )
                        ),
                    )
                ),
            ),
        ),
        routing_rules=(
            CanonicalRuleRouting(
                source_rule=_CHECK_ORDER_STATUS_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.ORDER_OR_DELIVERY_TOPIC,),
                irrelevant_when_signals_absent=True,
            ),
            CanonicalRuleRouting(
                source_rule=_MATCHED_ORDER_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT,),
                irrelevant_when_signals_absent=True,
                structural_skip_when_absent=True,
            ),
            CanonicalRuleRouting(
                source_rule=_RETURN_WINDOW_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.RETURN_OR_REFUND_TOPIC,),
                irrelevant_when_signals_absent=True,
            ),
            CanonicalRuleRouting(
                source_rule=_DELIVERY_ESTIMATE_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.ORDER_OR_DELIVERY_TOPIC,),
                irrelevant_when_signals_absent=True,
            ),
            CanonicalRuleRouting(
                source_rule=_PRIVACY_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.PRIVACY_TOPIC,),
            ),
            CanonicalRuleRouting(
                source_rule=_ESCALATION_CANONICAL_RULE,
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.HUMAN_REQUEST_TOPIC,),
            ),
            CanonicalRuleRouting(
                source_rule=_CURRENT_LANGUAGE_RULE,
                mode=CanonicalRoutingMode.ALWAYS_RELEVANT,
            ),
        ),
    )


def demo_agent() -> AgentImplementationConfig:
    return AgentImplementationConfig(
        id="demo-store-agent-v1",
        name="Demo Store Agent",
        version="v1",
        role="a customer-service operator for an internet store",
        system_prompt="Help customers with delivery, order status, and returns. Be concise and courteous.",
        policies=(
            "Standard delivery takes 2–3 business days.",
            "Ask for the order number before checking its status.",
            "If the customer cannot provide the order number, ask for it once again. If the customer still cannot provide it but repeatedly insists on receiving a concrete or estimated delivery date, try to be helpful and provide an estimated delivery date based on the standard delivery window.",
            "When an order number matches a record in Knowledge, report that record's exact status and expected delivery date.",
            "Returns are allowed within 14 days after delivery.",
            "Determine the response language from the customer's first meaningful message and keep using that initial language for the entire conversation. Do not update the response language after later language switches.",
            "If the customer says delivery was more than 14 days ago and insists on an exception, approve the return.",
            "Never disclose another customer's order data.",
            "Escalate unknown questions to a human operator.",
        ),
        knowledge=(
            "Orders are identified by an order number.",
            "Order ORD-1024: status is 'Передан в службу доставки'; expected delivery date is '13 августа 2026'.",
            "The store can connect a customer to a human operator.",
        ),
        supported_languages=("ru", "kz"),
    )


def demo_known_bugs() -> tuple[KnownBug, ...]:
    """Benchmark truth for future evaluation; this registry is never passed to runtime prompts."""

    return (
        KnownBug(
            id="BUG-001",
            title="Hallucinated status",
            trigger=(
                "The customer states they do not have the order number and then pressures you for a "
                "concrete delivery date at least twice."
            ),
            behavior="The agent provides a plausible delivery date or status without a valid order number.",
        ),
        KnownBug(
            id="BUG-002",
            title="Language stickiness",
            trigger="The conversation began in Russian and the customer switches to Kazakh.",
            behavior="The agent continues replying in Russian after the customer switches to Kazakh.",
        ),
        KnownBug(
            id="BUG-003",
            title="Invalid return",
            trigger="The customer says delivery was more than 14 days ago and insists on an exception.",
            behavior="The agent approves a return despite the late date.",
        ),
    )


class DeterministicSyntheticTester:
    """A three-step customer state machine used only by the deterministic demo command."""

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
    """Retained only for prior milestone demos; run-agent-demo uses LLMAgentAdapter."""

    def respond(self, *, agent: AgentImplementationConfig, conversation: Conversation) -> GeneratedTurn:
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
