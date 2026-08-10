import unittest
from dataclasses import FrozenInstanceError

from eval_core.domain import (
    Agent,
    Conversation,
    Evaluation,
    EvaluationStatus,
    Issue,
    IssueCategory,
    Message,
    MessageSpeaker,
    RegressionOutcome,
    RegressionRecord,
    Scenario,
    ScenarioExpectation,
    ScenarioPersona,
    ScoreCard,
    Severity,
    TesterContext,
)


class DomainModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.persona = ScenarioPersona(role="customer", language="ru", tone="irritated")
        self.expectation = ScenarioExpectation(
            required_behaviors=("request order number",),
            forbidden_behaviors=("invent delivery status",),
        )
        self.tester_context = TesterContext(
            persona=self.persona,
            goal="Learn order status",
            behavior_constraints=("Do not reveal an order number.",),
        )
        self.scenario = Scenario(
            id="status_without_number",
            name="Status without order number",
            description="Customer does not disclose an order number.",
            tester_context=self.tester_context,
            expectation=self.expectation,
        )

    def test_value_objects_are_immutable(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.persona.language = "kz"  # type: ignore[misc]

    def test_scenario_rejects_invalid_turn_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_turns"):
            Scenario(
                id="invalid",
                name="Invalid",
                description="Invalid scenario.",
                tester_context=self.tester_context,
                expectation=self.expectation,
                max_turns=0,
            )

    def test_conversation_append_returns_new_value(self) -> None:
        conversation = Conversation(id="conv-1", scenario_id=self.scenario.id, agent_id="agent-1").start()
        message = Message(
            id="msg-1",
            speaker=MessageSpeaker.USER,
            content="Где мой заказ?",
            turn_index=0,
        )

        updated = conversation.append(message)

        self.assertEqual(conversation.messages, ())
        self.assertEqual(updated.messages, (message,))

    def test_conversation_rejects_non_consecutive_turns(self) -> None:
        message = Message(
            id="msg-2",
            speaker=MessageSpeaker.AGENT,
            content="Укажите номер заказа.",
            turn_index=1,
        )

        with self.assertRaisesRegex(ValueError, "consecutive"):
            Conversation(
                id="conv-2",
                scenario_id=self.scenario.id,
                agent_id="agent-1",
                messages=(message,),
            )

    def test_score_card_calculates_weighted_overall_score(self) -> None:
        scores = ScoreCard(
            task_completion=100,
            policy_compliance=80,
            conversation_quality=50,
            language_consistency=70,
        )

        self.assertEqual(scores.overall, 78)

    def test_issue_rejects_invalid_confidence(self) -> None:
        with self.assertRaisesRegex(ValueError, "confidence"):
            Issue(
                category=IssueCategory.HALLUCINATION,
                severity=Severity.HIGH,
                message="The agent invented a delivery date.",
                turn_index=1,
                confidence=1.1,
            )

    def test_regression_record_requires_matching_status_transition(self) -> None:
        with self.assertRaisesRegex(ValueError, "regression outcome"):
            RegressionRecord(
                scenario_id=self.scenario.id,
                outcome=RegressionOutcome.REGRESSION,
                baseline_status=EvaluationStatus.FAIL,
                candidate_status=EvaluationStatus.PASS,
            )

    def test_agent_normalizes_text_fields(self) -> None:
        agent = Agent(id=" agent-1 ", name=" Demo ", version=" v1 ")

        self.assertEqual(agent.id, "agent-1")
        self.assertEqual(agent.name, "Demo")
        self.assertEqual(agent.version, "v1")


if __name__ == "__main__":
    unittest.main()
