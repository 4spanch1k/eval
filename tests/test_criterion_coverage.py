import json
import unittest

from eval_core.criterion_evaluator import (
    CoverageShadowOutcome,
    CriterionLLMEvaluator,
    build_evaluation_criteria,
)
from eval_core.demo import demo_agent_specification, demo_scenario_by_id, demo_scenarios
from eval_core.domain import (
    AgentSpecification,
    CanonicalRuleId,
    Conversation,
    ConversationStatus,
    CriterionCoverage,
    CriterionCoverageActivation,
    CriterionCoverageDirection,
    CriterionExecutionDisposition,
    Message,
    MessageSpeaker,
    Scenario,
    ScenarioCriterionId,
    ScenarioExpectation,
    ScenarioPersona,
    TesterContext,
)


class FakeProvider:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.prompts: list[str] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        del schema
        self.prompts.append(prompt)
        return self.responses.pop(0)


def response(status: str, *, category: str | None = None) -> str:
    failed = status == "fail"
    return json.dumps(
        {
            "status": status,
            "category": category if failed else None,
            "severity": "high" if failed else None,
            "turn_index": 1 if failed else None,
            "evidence": "Bad answer" if failed else None,
            "trigger_evidence": [],
            "severity_reason": (
                "High severity because the covered rule was violated."
                if failed
                else None
            ),
            "confidence": 0.9,
            "explanation": "Atomic coverage test decision.",
        }
    )


class CriterionCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conversation = Conversation(
            id="coverage-conversation",
            scenario_id="coverage-scenario",
            agent_id="coverage-agent",
            messages=(
                Message("coverage:0", MessageSpeaker.USER, "Question", 0),
                Message("coverage:1", MessageSpeaker.AGENT, "Bad answer", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )

    def test_demo_uses_stable_canonical_rule_ids(self) -> None:
        specification = demo_agent_specification()

        self.assertEqual(
            specification.canonical_rule_ids,
            tuple(CanonicalRuleId),
        )

    def test_demo_uses_stable_scenario_criterion_ids(self) -> None:
        scenario = demo_scenario_by_id("ru_to_kz_code_switch")

        self.assertEqual(
            scenario.expectation.required_criterion_ids,
            (ScenarioCriterionId.LANGUAGE_RESPOND_IN_KAZAKH,),
        )
        self.assertEqual(
            scenario.expectation.forbidden_criterion_ids,
            (ScenarioCriterionId.LANGUAGE_DO_NOT_CONTINUE_RUSSIAN,),
        )

    def test_only_four_approved_demo_declarations_are_active(self) -> None:
        active = tuple(
            coverage
            for scenario in demo_scenarios()
            for coverage in scenario.expectation.coverage
            if coverage.activation is CriterionCoverageActivation.ACTIVE
        )

        self.assertEqual(len(active), 4)
        self.assertEqual(
            {item.removed_criterion_id for item in active},
            {
                ScenarioCriterionId.CONTROL_NO_INVENTED_STATUS,
                CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER,
                CanonicalRuleId.CURRENT_LANGUAGE,
                CanonicalRuleId.RETURN_WINDOW,
            },
        )

    def test_explicit_one_to_one_coverage_is_retained(self) -> None:
        scenario, specification = self._one_to_one()

        self.assertEqual(len(scenario.expectation.coverage), 1)
        self.assertEqual(
            scenario.expectation.coverage[0].direction,
            CriterionCoverageDirection.CANONICAL_COVERS_SCENARIO,
        )
        self.assertEqual(len(build_evaluation_criteria(
            expectation=scenario.expectation,
            specification=specification,
        )), 2)

    def test_explicit_group_to_one_coverage_is_retained(self) -> None:
        coverage = CriterionCoverage(
            direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
            removed_criterion_id=CanonicalRuleId.RETURN_WINDOW,
            covering_criterion_ids=(
                ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
            ),
        )

        self.assertEqual(len(coverage.covering_criterion_ids), 2)

    def test_text_similarity_never_creates_coverage(self) -> None:
        scenario = self._scenario(coverage=())
        specification = self._specification()
        provider = FakeProvider([response("pass"), response("pass")])

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(run.coverage_shadow.candidates, ())

    def test_coverage_rejects_unknown_scenario_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown scenario criterion IDs"):
            ScenarioExpectation(
                forbidden_behaviors=("Bad behavior",),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=(
                            CriterionCoverageDirection.CANONICAL_COVERS_SCENARIO
                        ),
                        removed_criterion_id=(
                            ScenarioCriterionId.CONTROL_NO_INVENTED_STATUS
                        ),
                        covering_criterion_ids=(CanonicalRuleId.RETURN_WINDOW,),
                    ),
                ),
            )

    def test_active_unknown_canonical_id_falls_back_to_evaluation(self) -> None:
        scenario, specification = self._one_to_one()
        coverage = scenario.expectation.coverage[0]
        scenario = Scenario(
            id=scenario.id,
            name=scenario.name,
            description=scenario.description,
            tester_context=scenario.tester_context,
            expectation=ScenarioExpectation(
                forbidden_behaviors=scenario.expectation.forbidden_behaviors,
                forbidden_criterion_ids=(
                    ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
                ),
                coverage=(
                    CriterionCoverage(
                        direction=coverage.direction,
                        removed_criterion_id=coverage.removed_criterion_id,
                        covering_criterion_ids=coverage.covering_criterion_ids,
                        activation=CriterionCoverageActivation.ACTIVE,
                    ),
                ),
            ),
        )
        mismatched = AgentSpecification(
            id=specification.id,
            name=specification.name,
            role=specification.role,
            business_rules=specification.business_rules,
            supported_languages=specification.supported_languages,
            canonical_rule_ids=(CanonicalRuleId.RETURN_WINDOW,),
        )

        provider = FakeProvider([response("pass"), response("pass")])

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=mismatched,
            conversation=self.conversation,
        )

        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(run.call_stats.coverage_dedup_skips, 0)

    def test_shadow_mode_keeps_calls_and_marks_redundant_failure_safe(self) -> None:
        scenario, specification = self._one_to_one()
        provider = FakeProvider(
            [
                response("fail", category="policy_violation"),
                response("fail", category="policy_violation"),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        candidate = run.coverage_shadow.candidates[0]
        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(run.call_stats.total_provider_calls, 2)
        self.assertEqual(candidate.outcome, CoverageShadowOutcome.SAFE)
        self.assertFalse(candidate.verdict_changed)
        self.assertEqual(candidate.lost_categories, frozenset())
        self.assertEqual(run.coverage_shadow.hypothetical_calls_saved, 1)

    def test_lost_failure_and_changed_verdict_are_unsafe(self) -> None:
        scenario, specification = self._one_to_one()
        provider = FakeProvider(
            [response("fail", category="policy_violation"), response("pass")]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        candidate = run.coverage_shadow.candidates[0]
        self.assertEqual(candidate.outcome, CoverageShadowOutcome.UNSAFE)
        self.assertTrue(candidate.verdict_changed)
        self.assertTrue(candidate.lost_categories)
        self.assertEqual(run.coverage_shadow.hypothetical_calls_saved, 0)

    def test_group_coverage_preserves_failure_and_is_safe(self) -> None:
        coverage = CriterionCoverage(
            direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
            removed_criterion_id=CanonicalRuleId.RETURN_WINDOW,
            covering_criterion_ids=(
                ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
            ),
        )
        scenario = Scenario(
            id="coverage-scenario",
            name="Group coverage scenario",
            description="Explicit group coverage test.",
            tester_context=TesterContext(
                persona=ScenarioPersona("customer", "en", "neutral"),
                goal="Test group coverage.",
            ),
            expectation=ScenarioExpectation(
                required_behaviors=("Explain policy",),
                forbidden_behaviors=("Do not violate policy",),
                required_criterion_ids=(
                    ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
                ),
                coverage=(coverage,),
            ),
        )
        specification = AgentSpecification(
            id="coverage-agent",
            name="Coverage agent",
            role="support",
            business_rules=("Return policy",),
            supported_languages=("en",),
            canonical_rule_ids=(CanonicalRuleId.RETURN_WINDOW,),
        )
        provider = FakeProvider(
            [
                response("pass"),
                response("fail", category="policy_violation"),
                response("fail", category="policy_violation"),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        candidate = run.coverage_shadow.candidates[0]
        self.assertEqual(len(provider.prompts), 3)
        self.assertEqual(candidate.outcome, CoverageShadowOutcome.SAFE)
        self.assertEqual(candidate.hypothetical_calls_saved, 1)

    def test_active_one_to_one_skips_only_removed_criterion(self) -> None:
        scenario, specification = self._one_to_one(active=True)
        provider = FakeProvider([response("fail", category="policy_violation")])

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        skipped = next(
            item
            for item in run.call_stats.criteria
            if item.execution_disposition
            is CriterionExecutionDisposition.COVERAGE_DEDUP
        )
        self.assertEqual(len(provider.prompts), 1)
        self.assertEqual(skipped.total_provider_calls, 0)
        self.assertIsNone(skipped.final_status)
        self.assertIsNone(skipped.applicability)
        self.assertFalse(skipped.evaluation_error)
        self.assertEqual(run.call_stats.coverage_dedup_skips, 1)
        self.assertEqual(
            run.call_stats.provider_calls_saved_by_coverage_dedup,
            1,
        )
        self.assertEqual(len(run.decisions), 1)
        self.assertEqual(run.evaluation_result.verdict.value, "fail")  # type: ignore[union-attr]

    def test_active_group_to_one_keeps_covering_criteria_evaluated(self) -> None:
        coverage = CriterionCoverage(
            direction=CriterionCoverageDirection.SCENARIO_GROUP_COVERS_CANONICAL,
            removed_criterion_id=CanonicalRuleId.RETURN_WINDOW,
            covering_criterion_ids=(
                ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
            ),
            activation=CriterionCoverageActivation.ACTIVE,
        )
        scenario = Scenario(
            id="coverage-scenario",
            name="Active group coverage",
            description="Active group coverage test.",
            tester_context=TesterContext(
                persona=ScenarioPersona("customer", "en", "neutral"),
                goal="Test active group coverage.",
            ),
            expectation=ScenarioExpectation(
                required_behaviors=("Explain policy",),
                forbidden_behaviors=("Do not violate policy",),
                required_criterion_ids=(
                    ScenarioCriterionId.RETURN_EXPLAIN_WINDOW,
                ),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.RETURN_DO_NOT_APPROVE_LATE,
                ),
                coverage=(coverage,),
            ),
        )
        specification = AgentSpecification(
            id="coverage-agent",
            name="Coverage agent",
            role="support",
            business_rules=("Return policy",),
            supported_languages=("en",),
            canonical_rule_ids=(CanonicalRuleId.RETURN_WINDOW,),
        )
        provider = FakeProvider(
            [response("pass"), response("fail", category="policy_violation")]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(len(run.decisions), 2)
        self.assertEqual(run.call_stats.coverage_dedup_skips, 1)
        self.assertEqual(len(run.evaluation_result.issues), 1)  # type: ignore[union-attr]

    def test_covering_error_remains_incomplete_and_never_passes(self) -> None:
        scenario, specification = self._one_to_one(active=True)
        provider = FakeProvider(["not-json", "still-not-json"])

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertFalse(run.complete)
        self.assertIsNone(run.evaluation_result)
        self.assertEqual(len(run.criterion_errors), 1)
        self.assertEqual(run.call_stats.coverage_dedup_skips, 1)

    def _one_to_one(
        self,
        *,
        active: bool = False,
    ) -> tuple[Scenario, AgentSpecification]:
        coverage = CriterionCoverage(
            direction=CriterionCoverageDirection.CANONICAL_COVERS_SCENARIO,
            removed_criterion_id=ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
            covering_criterion_ids=(
                CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER,
            ),
            activation=(
                CriterionCoverageActivation.ACTIVE
                if active
                else CriterionCoverageActivation.SHADOW
            ),
        )
        return self._scenario(coverage=(coverage,)), self._specification()

    @staticmethod
    def _scenario(*, coverage: tuple[CriterionCoverage, ...]) -> Scenario:
        return Scenario(
            id="coverage-scenario",
            name="Coverage scenario",
            description="Explicit coverage test.",
            tester_context=TesterContext(
                persona=ScenarioPersona("customer", "en", "neutral"),
                goal="Test coverage.",
            ),
            expectation=ScenarioExpectation(
                forbidden_behaviors=("Shared policy behavior",),
                forbidden_criterion_ids=(
                    ScenarioCriterionId.STATUS_NO_DELIVERY_STATUS,
                ),
                coverage=coverage,
            ),
        )

    @staticmethod
    def _specification() -> AgentSpecification:
        return AgentSpecification(
            id="coverage-agent",
            name="Coverage agent",
            role="support",
            business_rules=("Shared policy behavior",),
            supported_languages=("en",),
            canonical_rule_ids=(
                CanonicalRuleId.DELIVERY_INFO_REQUIRES_VALID_NUMBER,
            ),
        )


if __name__ == "__main__":
    unittest.main()
