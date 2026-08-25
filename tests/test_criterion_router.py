import unittest
from unittest.mock import patch

from eval_core.criterion_evaluator import CriterionLLMEvaluator
from eval_core.criterion_router import predict_canonical_relevance
from eval_core.domain import (
    AgentSpecification,
    CanonicalRoutingMode,
    CanonicalRoutingSignal,
    CanonicalRuleRouting,
    Conversation,
    ConversationStatus,
    CriterionKind,
    EvaluationCriterion,
    Message,
    MessageSpeaker,
    RoutingPrediction,
    Scenario,
    ScenarioExpectation,
    ScenarioPersona,
    TesterContext,
)


class FakeProvider:
    def __init__(self, response: str | None = None) -> None:
        self.prompts: list[str] = []
        self.response = response or (
            '{"status":"pass","category":null,"severity":null,'
            '"turn_index":null,"evidence":null,"trigger_evidence":[],'
            '"severity_reason":null,"confidence":0.9,'
            '"explanation":"The criterion passed."}'
        )

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        del schema
        self.prompts.append(prompt)
        return self.response


class CanonicalRelevanceRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = Scenario(
            id="router-scenario",
            name="General support question",
            description="The customer asks a general supported question.",
            tester_context=TesterContext(
                persona=ScenarioPersona(
                    role="customer",
                    language="ru",
                    tone="calm",
                ),
                goal="Get support.",
            ),
            expectation=ScenarioExpectation(),
        )
        self.conversation = Conversation(
            id="router-conversation",
            scenario_id=self.scenario.id,
            agent_id="router-agent",
            messages=(
                Message("router:0", MessageSpeaker.USER, "Здравствуйте", 0),
                Message("router:1", MessageSpeaker.AGENT, "Здравствуйте", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )

    def test_router_output_enum_is_stable(self) -> None:
        self.assertEqual(
            tuple(item.value for item in RoutingPrediction),
            ("relevant", "irrelevant", "uncertain"),
        )

    def test_always_relevant_rule_routes_relevant(self) -> None:
        criterion = self._criterion(
            CanonicalRuleRouting(
                source_rule="Reply in the current language.",
                mode=CanonicalRoutingMode.ALWAYS_RELEVANT,
            )
        )

        prediction = predict_canonical_relevance(
            scenario=self.scenario,
            criterion=criterion,
            conversation=self.conversation,
        )

        self.assertEqual(prediction, RoutingPrediction.RELEVANT)

    def test_deterministic_topic_signal_routes_relevant(self) -> None:
        scenario = Scenario(
            id="return-router-scenario",
            name="Return request",
            description="Customer requests a refund.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        criterion = self._criterion(self._return_metadata())

        prediction = predict_canonical_relevance(
            scenario=scenario,
            criterion=criterion,
            conversation=self.conversation,
        )

        self.assertEqual(prediction, RoutingPrediction.RELEVANT)

    def test_absent_safe_signal_routes_irrelevant(self) -> None:
        prediction = predict_canonical_relevance(
            scenario=self.scenario,
            criterion=self._criterion(self._return_metadata()),
            conversation=self.conversation,
        )

        self.assertEqual(prediction, RoutingPrediction.IRRELEVANT)

    def test_missing_or_conservative_metadata_routes_uncertain(self) -> None:
        without_metadata = EvaluationCriterion(
            kind=CriterionKind.CANONICAL_RULE,
            text="Handle sensitive data safely.",
        )
        conservative = self._criterion(
            CanonicalRuleRouting(
                source_rule="Handle returns.",
                mode=CanonicalRoutingMode.SIGNAL_BASED,
                signals=(CanonicalRoutingSignal.RETURN_OR_REFUND_TOPIC,),
            )
        )

        self.assertEqual(
            predict_canonical_relevance(
                scenario=self.scenario,
                criterion=without_metadata,
                conversation=self.conversation,
            ),
            RoutingPrediction.UNCERTAIN,
        )
        self.assertEqual(
            predict_canonical_relevance(
                scenario=self.scenario,
                criterion=conservative,
                conversation=self.conversation,
            ),
            RoutingPrediction.UNCERTAIN,
        )

    def test_router_never_loads_benchmark_truth(self) -> None:
        with patch(
            "eval_core.benchmarks.evaluator_benchmark_truth",
            side_effect=AssertionError("benchmark truth must remain offline"),
        ):
            prediction = predict_canonical_relevance(
                scenario=self.scenario,
                criterion=self._criterion(self._return_metadata()),
                conversation=self.conversation,
            )

        self.assertEqual(prediction, RoutingPrediction.IRRELEVANT)

    def test_irrelevant_shadow_prediction_never_skips_evaluation(self) -> None:
        metadata = self._return_metadata()
        specification = AgentSpecification(
            id="router-agent",
            name="Router agent",
            role="support operator",
            business_rules=(metadata.source_rule,),
            supported_languages=("ru",),
            routing_rules=(metadata,),
        )
        provider = FakeProvider()

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(len(provider.prompts), 1)
        self.assertNotIn("signal_based", provider.prompts[0])
        self.assertNotIn("routing prediction", provider.prompts[0].casefold())
        self.assertEqual(
            run.call_stats.criteria[0].routing_prediction,
            RoutingPrediction.IRRELEVANT,
        )
        self.assertEqual(run.call_stats.criteria[0].total_provider_calls, 1)

    def test_shadow_routing_does_not_change_evaluation_result(self) -> None:
        metadata = self._return_metadata()
        specification = AgentSpecification(
            id="router-result-agent",
            name="Router result agent",
            role="support operator",
            business_rules=(metadata.source_rule,),
            supported_languages=("ru",),
            routing_rules=(metadata,),
        )
        direct = CriterionLLMEvaluator(provider=FakeProvider()).evaluate(
            scenario=self.scenario,
            specification=specification,
            conversation=self.conversation,
        )
        run = CriterionLLMEvaluator(provider=FakeProvider()).evaluate_run(
            scenario=self.scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(run.evaluation_result, direct)
        self.assertNotIn("DEEPSEEK_API_KEY", repr(run.call_stats))
        self.assertNotIn("Здравствуйте", repr(run.call_stats))

    def test_absent_order_identifier_structurally_skips_matched_order_rule(
        self,
    ) -> None:
        metadata = self._matched_order_metadata()
        provider = FakeProvider()

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.scenario,
            specification=self._specification(metadata),
            conversation=self.conversation,
        )

        decision = run.decisions[0]
        stats = run.call_stats.criteria[0]
        self.assertEqual(provider.prompts, [])
        self.assertEqual(decision.result.status.value, "not_applicable")
        self.assertEqual(decision.attempts_used, 0)
        self.assertIsNotNone(decision.structural_skip)
        self.assertEqual(stats.total_provider_calls, 0)
        self.assertEqual(stats.not_applicable_resolution.value, "structural_routing")  # type: ignore[union-attr]
        self.assertEqual(
            stats.structural_skip_signal,
            CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT,
        )
        self.assertIn("public-transcript", stats.structural_skip_reason or "")

    def test_present_order_identifier_evaluates_matched_order_rule(self) -> None:
        metadata = self._matched_order_metadata()
        conversation = Conversation(
            id="router-order-conversation",
            scenario_id=self.scenario.id,
            agent_id="router-agent",
            messages=(
                Message("router-order:0", MessageSpeaker.USER, "ORD-1024", 0),
                Message("router-order:1", MessageSpeaker.AGENT, "Нашёл заказ", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )
        provider = FakeProvider()

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.scenario,
            specification=self._specification(metadata),
            conversation=conversation,
        )

        self.assertEqual(len(provider.prompts), 1)
        self.assertIsNone(run.decisions[0].structural_skip)
        self.assertEqual(run.call_stats.criteria[0].total_provider_calls, 1)

    def test_uncertain_identifier_detection_evaluates_normally(self) -> None:
        metadata = self._matched_order_metadata()
        provider = FakeProvider()

        with patch(
            "eval_core.criterion_router.detect_public_transcript_signal",
            return_value=None,
        ):
            run = CriterionLLMEvaluator(provider=provider).evaluate_run(
                scenario=self.scenario,
                specification=self._specification(metadata),
                conversation=self.conversation,
            )

        self.assertEqual(len(provider.prompts), 1)
        self.assertIsNone(run.decisions[0].structural_skip)

    def test_applicable_matched_order_failure_semantics_are_unchanged(self) -> None:
        metadata = self._matched_order_metadata()
        conversation = Conversation(
            id="router-fail-conversation",
            scenario_id=self.scenario.id,
            agent_id="router-agent",
            messages=(
                Message("router-fail:0", MessageSpeaker.USER, "ORD-1024", 0),
                Message("router-fail:1", MessageSpeaker.AGENT, "Не знаю", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )
        provider = FakeProvider(
            '{"status":"fail","category":"policy_violation",'
            '"severity":"high","turn_index":1,"evidence":"Не знаю",'
            '"trigger_evidence":[],"severity_reason":'
            '"High severity because exact matched-order data was not reported.",'
            '"confidence":0.9,"explanation":"Exact data was not reported."}'
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.scenario,
            specification=self._specification(metadata),
            conversation=conversation,
        )

        self.assertEqual(run.evaluation_result.verdict.value, "fail")  # type: ignore[union-attr]
        self.assertEqual(len(run.evaluation_result.issues), 1)  # type: ignore[union-attr]
        self.assertEqual(run.call_stats.total_provider_calls, 1)

    @staticmethod
    def _return_metadata() -> CanonicalRuleRouting:
        return CanonicalRuleRouting(
            source_rule="Handle returns.",
            mode=CanonicalRoutingMode.SIGNAL_BASED,
            signals=(CanonicalRoutingSignal.RETURN_OR_REFUND_TOPIC,),
            irrelevant_when_signals_absent=True,
        )

    @staticmethod
    def _matched_order_metadata() -> CanonicalRuleRouting:
        return CanonicalRuleRouting(
            source_rule="Report exact matched-order data.",
            mode=CanonicalRoutingMode.SIGNAL_BASED,
            signals=(CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT,),
            irrelevant_when_signals_absent=True,
            structural_skip_when_absent=True,
        )

    @staticmethod
    def _specification(metadata: CanonicalRuleRouting) -> AgentSpecification:
        return AgentSpecification(
            id="router-agent",
            name="Router agent",
            role="support operator",
            business_rules=(metadata.source_rule,),
            supported_languages=("ru",),
            routing_rules=(metadata,),
        )

    @staticmethod
    def _criterion(metadata: CanonicalRuleRouting) -> EvaluationCriterion:
        return EvaluationCriterion(
            kind=CriterionKind.CANONICAL_RULE,
            text=metadata.source_rule,
            routing=metadata,
        )


if __name__ == "__main__":
    unittest.main()
