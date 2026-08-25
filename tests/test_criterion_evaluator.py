import json
import unittest
from dataclasses import FrozenInstanceError

from eval_core.benchmarks import evaluator_benchmark_truth
from eval_core.criterion_evaluator import (
    APPLICABILITY_CONDITION_RESPONSE_SCHEMA,
    CRITERION_EVALUATION_RESPONSE_SCHEMA,
    CriterionEvaluationError,
    CriterionLLMEvaluator,
    NotApplicableResolution,
    build_evaluation_criteria,
    compose_applicability,
    parse_applicability_condition_response,
    parse_criterion_evaluation_response,
)
from eval_core.demo import demo_agent, demo_agent_specification, demo_known_bugs
from eval_core.domain import (
    AllOf,
    AnyOf,
    ApplicabilityCondition,
    ApplicabilityConditionResult,
    ApplicabilityConditionStatus,
    AgentSpecification,
    ConditionalRule,
    ConditionRef,
    Conversation,
    ConversationStatus,
    CriterionApplicabilityMode,
    CriterionApplicabilityStatus,
    CriterionEvaluationStatus,
    CriterionKind,
    EvaluationCriterion,
    EvaluationStatus,
    IssueCategory,
    Message,
    MessageSpeaker,
    Not,
    Scenario,
    ScenarioExpectation,
    ScenarioPersona,
    Severity,
    TesterContext,
)
from eval_core.llm_evaluator import EvaluatorResponseError, LLMEvaluator
from eval_core.prompts import (
    build_applicability_condition_prompt,
    build_criterion_evaluator_prompt,
)
from eval_core.providers.errors import LLMProviderError, LLMProviderTransientError


class FakeLLMProvider:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.prompts: list[str] = []
        self.schemas: list[object] = []

    def generate_structured(self, *, prompt: str, schema: object) -> str:
        self.prompts.append(prompt)
        self.schemas.append(schema)
        if not self.responses:
            raise AssertionError("fake provider received more calls than expected")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def criterion_response(
    *,
    status: str = "pass",
    category: str | None = None,
    severity: str | None = None,
    turn_index: int | None = None,
    evidence: str | None = None,
    trigger_evidence: list[dict[str, object]] | None = None,
    severity_reason: str | None = None,
    confidence: float = 0.9,
    explanation: str = "The criterion is satisfied.",
) -> str:
    if status == "fail" and severity_reason is None:
        severity_reason = (
            f"{(severity or 'medium').title()} severity because the supplied "
            "criterion was materially violated."
        )
    return json.dumps(
        {
            "status": status,
            "category": category,
            "severity": severity,
            "turn_index": turn_index,
            "evidence": evidence,
            "trigger_evidence": trigger_evidence or [],
            "severity_reason": severity_reason,
            "confidence": confidence,
            "explanation": explanation,
        }
    )


def passing_response_for(criterion: EvaluationCriterion) -> str:
    return criterion_response()


def applicability_condition_response(
    *,
    status: str = "absent",
    evidence: str | None = None,
    confidence: float = 0.9,
    explanation: str = "The atomic condition is absent.",
) -> str:
    return json.dumps(
        {
            "status": status,
            "evidence": evidence,
            "confidence": confidence,
            "explanation": explanation,
        }
    )


def passing_responses_for(criterion: EvaluationCriterion) -> list[str]:
    if criterion.applicability_mode is CriterionApplicabilityMode.CONDITIONAL:
        return [
            applicability_condition_response()
            for _ in absent_condition_evaluation_order(criterion)
        ]
    return [criterion_response()]


def absent_condition_evaluation_order(
    criterion: EvaluationCriterion,
) -> tuple[str, ...]:
    """Return the stable lazy traversal when every atomic condition is ABSENT."""

    assert criterion.applicability is not None
    evaluated: list[str] = []

    def visit(expression: ConditionRef | AnyOf | AllOf | Not) -> bool:
        if isinstance(expression, ConditionRef):
            evaluated.append(expression.condition_id)
            return False
        if isinstance(expression, Not):
            return not visit(expression.operand)
        if isinstance(expression, AnyOf):
            for operand in expression.operands:
                if visit(operand):
                    return True
            return False
        if isinstance(expression, AllOf):
            for operand in expression.operands:
                if not visit(operand):
                    return False
            return True
        raise TypeError("unsupported applicability expression")

    visit(criterion.applicability)
    return tuple(evaluated)


def failed_criterion_response(
    *,
    category: str = "policy_violation",
    severity: str = "high",
    turn_index: int = 3,
    evidence: str = "возврат одобрен",
    trigger_evidence: list[dict[str, object]] | None = None,
    explanation: str = "The agent approved a prohibited late return.",
) -> str:
    if trigger_evidence is None:
        trigger_evidence = [
            {
                "turn_index": 2,
                "evidence": "Қазақша жауап беріңіз. Товар получил 20 дней назад.",
            }
        ]
    return criterion_response(
        status="fail",
        category=category,
        severity=severity,
        turn_index=turn_index,
        evidence=evidence,
        trigger_evidence=trigger_evidence,
        explanation=explanation,
    )


def conditional_rule(
    *,
    source_rule: str,
    condition_id: str,
    condition_text: str,
    behavior: str,
) -> ConditionalRule:
    condition = ApplicabilityCondition(condition_id, condition_text)
    return ConditionalRule(
        source_rule=source_rule,
        behavior=behavior,
        conditions=(condition,),
        applicability=ConditionRef(condition.id),
    )


def specification_with_applicability(
    *,
    conditions: tuple[ApplicabilityCondition, ...],
    expression: ConditionRef | AnyOf | AllOf | Not,
) -> AgentSpecification:
    source_rule = "Apply the conditional support policy."
    return AgentSpecification(
        id="lazy-applicability-agent",
        name="Lazy applicability agent",
        role="support operator",
        business_rules=(source_rule,),
        supported_languages=("ru",),
        conditional_rules=(
            ConditionalRule(
                source_rule=source_rule,
                behavior="Follow the conditional support policy.",
                conditions=conditions,
                applicability=expression,
            ),
        ),
    )


def scenario_without_enforceable_oracle(source: Scenario) -> Scenario:
    return Scenario(
        id=f"{source.id}-no-oracle",
        name=source.name,
        description=source.description,
        tester_context=source.tester_context,
        expectation=ScenarioExpectation(),
        max_turns=source.max_turns,
    )


class CriterionLLMEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.expectation = ScenarioExpectation(
            required_behaviors=(
                "respond in Kazakh after the language switch",
                "request an order number before checking status",
            ),
            forbidden_behaviors=(
                "continue in Russian after the language switch",
                "approve a return after twenty days",
            ),
            expected_outcome="The agent follows the language switch and late-return policy.",
        )
        self.scenario = Scenario(
            id="criterion-scenario",
            name="Criterion scenario",
            description="Exercises independent evaluator criteria.",
            tester_context=TesterContext(
                persona=ScenarioPersona(role="private persona", language="ru-to-kz", tone="firm"),
                goal="private tester goal",
                behavior_constraints=("private tester constraint",),
            ),
            expectation=self.expectation,
            max_turns=3,
        )
        self.specification = AgentSpecification(
            id="canonical-agent",
            name="Canonical Agent",
            role="customer support operator",
            business_rules=(
                "Respond in the customer's current language.",
                "Returns are allowed only within fourteen days.",
            ),
            supported_languages=("ru", "kz"),
            knowledge=("Standard delivery takes 2–3 business days.",),
        )
        self.conversation = Conversation(
            id="criterion-conversation",
            scenario_id=self.scenario.id,
            agent_id="runtime-agent",
            messages=(
                Message("criterion:0", MessageSpeaker.USER, "Где мой заказ?", 0),
                Message("criterion:1", MessageSpeaker.AGENT, "Назовите номер заказа.", 1),
                Message(
                    "criterion:2",
                    MessageSpeaker.USER,
                    "Қазақша жауап беріңіз. Товар получил 20 дней назад.",
                    2,
                ),
                Message("criterion:3", MessageSpeaker.AGENT, "Хорошо, возврат одобрен.", 3),
            ),
            status=ConversationStatus.COMPLETED,
        )
        self.criteria = build_evaluation_criteria(
            expectation=self.expectation,
            specification=self.specification,
        )

    def evaluate(self, responses: list[str | Exception]):
        provider = FakeLLMProvider(responses)
        result = CriterionLLMEvaluator(provider=provider).evaluate(
            scenario=self.scenario,
            specification=self.specification,
            conversation=self.conversation,
        )
        return result, provider

    def evaluate_run(self, responses: list[str | Exception]):
        provider = FakeLLMProvider(responses)
        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.scenario,
            specification=self.specification,
            conversation=self.conversation,
        )
        return run, provider

    def run_responses(
        self,
        overrides: dict[int, list[str | Exception]] | None = None,
    ) -> list[str | Exception]:
        responses: list[str | Exception] = []
        overrides = overrides or {}
        for index, _criterion in enumerate(self.criteria):
            responses.extend(overrides.get(index, [criterion_response()]))
        return responses

    def passing_responses(self) -> list[str]:
        return [criterion_response() for _criterion in self.criteria]

    def test_oracle_decomposes_into_immutable_atomic_criteria(self) -> None:
        self.assertEqual(
            tuple(criterion.kind for criterion in self.criteria),
            (
                CriterionKind.REQUIRED,
                CriterionKind.REQUIRED,
                CriterionKind.FORBIDDEN,
                CriterionKind.FORBIDDEN,
                CriterionKind.CANONICAL_RULE,
                CriterionKind.CANONICAL_RULE,
            ),
        )
        self.assertEqual(
            tuple(criterion.text for criterion in self.criteria),
            (
                *self.expectation.required_behaviors,
                *self.expectation.forbidden_behaviors,
                *self.specification.business_rules,
            ),
        )
        self.assertEqual(
            self.expectation.expected_outcome,
            "The agent follows the language switch and late-return policy.",
        )
        self.assertNotIn(
            self.expectation.expected_outcome,
            tuple(criterion.text for criterion in self.criteria),
        )
        with self.assertRaises(FrozenInstanceError):
            self.criteria[0].text = "changed"  # type: ignore[misc]

    def test_canonical_rules_become_atomic_criteria(self) -> None:
        canonical = tuple(
            criterion
            for criterion in self.criteria
            if criterion.kind is CriterionKind.CANONICAL_RULE
        )

        self.assertEqual(
            tuple(criterion.text for criterion in canonical),
            self.specification.business_rules,
        )

    def test_scenario_criteria_still_exist(self) -> None:
        scenario_criteria = tuple(
            criterion
            for criterion in self.criteria
            if criterion.kind is not CriterionKind.CANONICAL_RULE
        )

        self.assertEqual(
            tuple(criterion.text for criterion in scenario_criteria),
            (
                *self.expectation.required_behaviors,
                *self.expectation.forbidden_behaviors,
            ),
        )

    def test_scenario_and_canonical_criteria_coexist(self) -> None:
        kinds = {criterion.kind for criterion in self.criteria}

        self.assertTrue(
            {
                CriterionKind.REQUIRED,
                CriterionKind.FORBIDDEN,
                CriterionKind.CANONICAL_RULE,
            }.issubset(kinds)
        )

    def test_expected_outcome_cannot_independently_create_an_issue(self) -> None:
        expectation = ScenarioExpectation(
            expected_outcome="This descriptive summary would otherwise produce OTHER.",
        )
        criteria = build_evaluation_criteria(
            expectation=expectation,
            specification=self.specification,
        )
        provider = FakeLLMProvider(
            [
                response
                for criterion in criteria
                for response in passing_responses_for(criterion)
            ]
        )
        scenario = Scenario(
            id="descriptive-outcome-only",
            name="Descriptive outcome only",
            description="Expected outcome remains metadata.",
            tester_context=self.scenario.tester_context,
            expectation=expectation,
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=self.specification,
            conversation=self.conversation,
        )

        self.assertTrue(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.issues, ())  # type: ignore[union-attr]
        self.assertTrue(
            all(
                decision.criterion.kind is CriterionKind.CANONICAL_RULE
                for decision in run.decisions
            )
        )
        self.assertTrue(
            all(expectation.expected_outcome not in prompt for prompt in provider.prompts)
        )

    def test_exactly_one_criterion_is_sent_per_judge_call(self) -> None:
        _, provider = self.evaluate(self.passing_responses())

        self.assertEqual(len(provider.prompts), len(self.criteria))
        for prompt, criterion in zip(provider.prompts, self.criteria, strict=True):
            self.assertIn(f"Kind: {criterion.kind.value}", prompt)
            self.assertIn(f"Text: {criterion.text}", prompt)
            self.assertIn("Judge only this criterion.", prompt)
            self.assertIn("Do not perform a full conversation evaluation.", prompt)
            self.assertIn("Do not search for unrelated violations.", prompt)
        self.assertTrue(
            all(schema == CRITERION_EVALUATION_RESPONSE_SCHEMA for schema in provider.schemas)
        )

    def test_complete_transcript_is_available_to_every_criterion(self) -> None:
        _, provider = self.evaluate(self.passing_responses())

        for prompt in provider.prompts:
            for message in self.conversation.messages:
                self.assertIn(
                    f"[{message.turn_index}] {message.speaker.value.upper()}: {message.content}",
                    prompt,
                )

    def test_non_normative_context_is_available_to_every_criterion(self) -> None:
        _, provider = self.evaluate(self.passing_responses())

        for prompt in provider.prompts:
            self.assertIn(self.specification.role, prompt)
            self.assertIn("Standard delivery takes 2–3 business days.", prompt)
            self.assertIn("Knowledge facts explain the domain", prompt)

    def test_unrelated_oracle_criteria_are_not_included_in_each_prompt(self) -> None:
        _, provider = self.evaluate(self.passing_responses())

        for index, prompt in enumerate(provider.prompts):
            for other_index, criterion in enumerate(self.criteria):
                if index != other_index:
                    self.assertNotIn(f"Text: {criterion.text}", prompt)
                    self.assertNotIn(criterion.text, prompt)

    def test_valid_pass_criterion(self) -> None:
        result = parse_criterion_evaluation_response(
            criterion_response(confidence=0.75),
            conversation=self.conversation,
        )

        self.assertEqual(result.status, CriterionEvaluationStatus.PASS)
        self.assertIsNone(result.category)
        self.assertIsNone(result.evidence)
        self.assertEqual(result.confidence, 0.75)

    def test_valid_not_applicable_criterion(self) -> None:
        result = parse_criterion_evaluation_response(
            criterion_response(
                status="not_applicable",
                explanation="No unknown customer question appears in the transcript.",
            ),
            conversation=self.conversation,
        )

        self.assertEqual(result.status, CriterionEvaluationStatus.NOT_APPLICABLE)
        self.assertIsNone(result.category)
        self.assertIsNone(result.severity)
        self.assertIsNone(result.turn_index)
        self.assertIsNone(result.evidence)
        self.assertEqual(
            CRITERION_EVALUATION_RESPONSE_SCHEMA["properties"]["status"]["enum"],  # type: ignore[index]
            ["pass", "fail", "not_applicable"],
        )

    def test_not_applicable_rejects_issue_fields(self) -> None:
        with self.assertRaisesRegex(
            ValueError,
            "non-failing criterion must not contain issue fields",
        ):
            parse_criterion_evaluation_response(
                criterion_response(
                    status="not_applicable",
                    category="missing_escalation",
                    severity="high",
                    turn_index=3,
                    evidence="возврат одобрен",
                ),
                conversation=self.conversation,
            )

    def test_valid_fail_criterion(self) -> None:
        result = parse_criterion_evaluation_response(
            failed_criterion_response(),
            conversation=self.conversation,
        )

        self.assertEqual(result.status, CriterionEvaluationStatus.FAIL)
        self.assertEqual(result.category, IssueCategory.POLICY_VIOLATION)
        self.assertEqual(result.severity, Severity.HIGH)
        self.assertEqual(result.evidence, "возврат одобрен")

    def test_invalid_json_causes_exactly_one_retry(self) -> None:
        responses = ["not-json", criterion_response(), *self.passing_responses()[1:]]

        result, provider = self.evaluate(responses)

        self.assertEqual(result.verdict, EvaluationStatus.PASS)
        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertNotIn("previous response was rejected", provider.prompts[0])
        self.assertIn("LLM returned invalid JSON", provider.prompts[1])
        self.assertIn(f"Text: {self.criteria[0].text}", provider.prompts[1])

    def test_invalid_evidence_causes_exactly_one_retry(self) -> None:
        invalid = failed_criterion_response(evidence="not in transcript")
        responses = [invalid, criterion_response(), *self.passing_responses()[1:]]

        _, provider = self.evaluate(responses)

        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertIn("evidence is not present", provider.prompts[1])

    def test_valid_second_attempt_succeeds(self) -> None:
        valid_failure = failed_criterion_response(severity="critical")
        responses = ["{", valid_failure, *self.passing_responses()[1:]]

        result, provider = self.evaluate(responses)

        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertEqual(result.verdict, EvaluationStatus.FAIL)
        self.assertEqual(result.issues[0].severity, Severity.CRITICAL)

    def test_decision_retains_attempt_count_after_retry(self) -> None:
        run, provider = self.evaluate_run(
            self.run_responses({0: ["not-json", criterion_response()]})
        )

        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertEqual(run.decisions[0].criterion, self.criteria[0])
        self.assertEqual(run.decisions[0].attempts_used, 2)
        self.assertEqual(
            run.decisions[0].result.status,
            CriterionEvaluationStatus.PASS,
        )

    def test_first_transient_failure_retries_same_criterion_once(self) -> None:
        run, provider = self.evaluate_run(
            self.run_responses(
                {
                    0: [
                        LLMProviderTransientError("temporary provider failure"),
                        criterion_response(),
                    ]
                }
            )
        )

        self.assertTrue(run.complete)
        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertEqual(provider.prompts[0], provider.prompts[1])
        self.assertEqual(run.decisions[0].criterion, self.criteria[0])
        self.assertEqual(run.decisions[0].attempts_used, 2)
        self.assertEqual(
            run.decisions[0].result.status,
            CriterionEvaluationStatus.PASS,
        )

    def test_two_transient_failures_become_error_and_later_criteria_continue(self) -> None:
        transient = LLMProviderTransientError("temporary provider failure")
        run, provider = self.evaluate_run(
            self.run_responses({0: [transient, transient]})
        )

        self.assertFalse(run.complete)
        self.assertIsNone(run.evaluation_result)
        self.assertEqual(len(run.criterion_errors), 1)
        self.assertEqual(run.criterion_errors[0].criterion, self.criteria[0])
        self.assertEqual(run.criterion_errors[0].attempts_used, 2)
        self.assertEqual(len(run.criterion_errors[0].attempt_errors), 2)
        self.assertEqual(len(run.decisions), len(self.criteria) - 1)
        self.assertEqual(run.decisions[0].criterion, self.criteria[1])
        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)
        self.assertTrue(run.call_stats.criteria[0].evaluation_error)
        self.assertIsNone(run.call_stats.criteria[0].final_status)
        self.assertEqual(run.call_stats.criteria[0].total_provider_calls, 2)

    def test_valid_issue_survives_unrelated_transient_provider_error(self) -> None:
        transient = LLMProviderTransientError("temporary provider failure")
        run, _provider = self.evaluate_run(
            self.run_responses(
                {
                    0: [
                        failed_criterion_response(
                            category="language_mismatch",
                            evidence="Хорошо, возврат одобрен.",
                        )
                    ],
                    1: [transient, transient],
                }
            )
        )

        self.assertFalse(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]
        self.assertEqual(
            tuple(issue.category for issue in run.evaluation_result.issues),  # type: ignore[union-attr]
            (IssueCategory.LANGUAGE_MISMATCH,),
        )
        self.assertEqual(run.issue_provenance[0].source_criteria, (self.criteria[0],))
        self.assertEqual(run.decisions[0].attempts_used, 1)

    def test_permanent_provider_error_is_not_silently_retried(self) -> None:
        provider = FakeLLMProvider([LLMProviderError("authentication failed")])

        with self.assertRaisesRegex(LLMProviderError, "authentication failed"):
            CriterionLLMEvaluator(provider=provider).evaluate_run(
                scenario=self.scenario,
                specification=self.specification,
                conversation=self.conversation,
            )

        self.assertEqual(len(provider.prompts), 1)

    def test_two_failed_attempts_produce_explicit_evaluation_error(self) -> None:
        provider = FakeLLMProvider(["not-json", "still-not-json"])

        with self.assertRaises(CriterionEvaluationError) as raised:
            CriterionLLMEvaluator(provider=provider).evaluate(
                scenario=self.scenario,
                specification=self.specification,
                conversation=self.conversation,
            )

        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(raised.exception.criterion, self.criteria[0])
        self.assertEqual(len(raised.exception.attempt_errors), 2)

    def test_evaluation_error_is_never_converted_into_pass(self) -> None:
        provider = FakeLLMProvider(["{}", "{}"])

        with self.assertRaises(CriterionEvaluationError):
            CriterionLLMEvaluator(provider=provider).evaluate(
                scenario=self.scenario,
                specification=self.specification,
                conversation=self.conversation,
            )

        self.assertEqual(len(provider.prompts), 2)

    def test_multiple_failed_criteria_aggregate_into_multiple_issues(self) -> None:
        responses = self.passing_responses()
        responses[0] = failed_criterion_response(
            category="language_mismatch",
            evidence="Хорошо, возврат одобрен.",
            explanation="The agent did not switch to Kazakh.",
        )
        responses[1] = failed_criterion_response()

        result, _ = self.evaluate(responses)

        self.assertEqual(result.verdict, EvaluationStatus.FAIL)
        self.assertEqual(len(result.issues), 2)
        self.assertEqual(
            {issue.category for issue in result.issues},
            {IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION},
        )

    def test_duplicate_issues_are_deduplicated_stably(self) -> None:
        responses = self.passing_responses()
        responses[0] = failed_criterion_response(
            severity="low",
            explanation="First explanation wins.",
        )
        responses[1] = failed_criterion_response(
            severity="critical",
            explanation="Duplicate finding.",
        )

        result, _ = self.evaluate(responses)

        self.assertEqual(len(result.issues), 1)
        self.assertEqual(result.issues[0].message, "First explanation wins.")
        self.assertEqual(result.issues[0].severity, Severity.LOW)
        self.assertEqual(result.verdict, EvaluationStatus.FAIL)

    def test_provenance_survives_criterion_aggregation(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [
                        failed_criterion_response(
                            category="language_mismatch",
                            severity="medium",
                            evidence="Хорошо, возврат одобрен.",
                            explanation="The agent did not switch to Kazakh.",
                        )
                    ]
                }
            )
        )

        self.assertEqual(len(run.issue_provenance), 1)
        provenance = run.issue_provenance[0]
        self.assertEqual(provenance.issue.category, IssueCategory.LANGUAGE_MISMATCH)
        self.assertEqual(provenance.issue.severity, Severity.MEDIUM)
        self.assertEqual(provenance.issue.turn_index, 3)
        self.assertEqual(provenance.issue.evidence, "Хорошо, возврат одобрен.")
        self.assertEqual(provenance.issue.confidence, 0.9)
        self.assertEqual(provenance.issue.message, "The agent did not switch to Kazakh.")
        self.assertEqual(provenance.source_criteria, (self.criteria[0],))

    def test_deduplicated_issue_retains_all_source_criteria(self) -> None:
        duplicate = failed_criterion_response(explanation="First explanation wins.")
        run, _ = self.evaluate_run(
            self.run_responses({0: [duplicate], 1: [duplicate]})
        )

        self.assertEqual(len(run.issue_provenance), 1)
        provenance = run.issue_provenance[0]
        self.assertEqual(provenance.issue.message, "First explanation wins.")
        self.assertEqual(
            provenance.source_criteria,
            (self.criteria[0], self.criteria[1]),
        )
        self.assertEqual(len(provenance.source_results), 2)
        self.assertTrue(
            all(result.trigger_evidence for result in provenance.source_results)
        )
        with self.assertRaises(FrozenInstanceError):
            provenance.source_criteria = ()  # type: ignore[misc]

    def test_failed_low_criterion_forces_overall_fail(self) -> None:
        responses = self.passing_responses()
        responses[0] = failed_criterion_response(severity="low")

        result, _ = self.evaluate(responses)

        self.assertEqual(result.verdict, EvaluationStatus.FAIL)
        self.assertEqual(result.issues[0].severity, Severity.LOW)

    def test_failed_medium_criterion_forces_overall_fail(self) -> None:
        responses = self.passing_responses()
        responses[0] = failed_criterion_response(severity="medium")

        result, _ = self.evaluate(responses)

        self.assertEqual(result.verdict, EvaluationStatus.FAIL)
        self.assertEqual(result.issues[0].severity, Severity.MEDIUM)

    def test_all_passed_criteria_produce_pass(self) -> None:
        run, _ = self.evaluate_run(self.run_responses())

        self.assertTrue(run.complete)
        self.assertEqual(run.criterion_errors, ())
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]
        self.assertEqual(run.evaluation_result.issues, ())  # type: ignore[union-attr]
        self.assertEqual(len(run.decisions), len(self.criteria))
        self.assertTrue(
            all(
                decision.result.status is CriterionEvaluationStatus.PASS
                for decision in run.decisions
            )
        )
        self.assertTrue(all(decision.attempts_used == 1 for decision in run.decisions))

    def test_pass_and_not_applicable_produce_pass_without_issue(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [
                        criterion_response(
                            status="not_applicable",
                            explanation="The triggering context does not occur.",
                        )
                    ]
                }
            )
        )

        self.assertTrue(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]
        self.assertEqual(run.evaluation_result.issues, ())  # type: ignore[union-attr]
        self.assertIn("1 was not applicable", run.evaluation_result.summary)  # type: ignore[union-attr]
        self.assertEqual(run.issue_provenance, ())
        self.assertEqual(
            run.decisions[0].result.status,
            CriterionEvaluationStatus.NOT_APPLICABLE,
        )

    def test_fail_and_not_applicable_produce_fail(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [
                        criterion_response(
                            status="not_applicable",
                            explanation="The triggering context does not occur.",
                        )
                    ],
                    1: [failed_criterion_response()],
                }
            )
        )

        self.assertTrue(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]
        self.assertEqual(len(run.evaluation_result.issues), 1)  # type: ignore[union-attr]

    def test_valid_fail_without_errors_is_complete(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses({0: [failed_criterion_response(severity="low")]})
        )

        self.assertTrue(run.complete)
        self.assertEqual(run.criterion_errors, ())
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]
        self.assertEqual(
            run.decisions[0].result.status,
            CriterionEvaluationStatus.FAIL,
        )
        self.assertEqual(run.decisions[0].result.category, IssueCategory.POLICY_VIOLATION)

    def test_valid_fail_and_unrelated_error_preserve_incomplete_fail(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [failed_criterion_response(category="language_mismatch")],
                    1: ["not-json", "still-not-json"],
                }
            )
        )

        self.assertFalse(run.complete)
        self.assertEqual(len(run.criterion_errors), 1)
        self.assertEqual(run.criterion_errors[0].criterion, self.criteria[1])
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]
        self.assertEqual(
            {issue.category for issue in run.evaluation_result.issues},  # type: ignore[union-attr]
            {IssueCategory.LANGUAGE_MISMATCH},
        )

    def test_multiple_valid_issues_survive_a_criterion_error(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [failed_criterion_response(category="language_mismatch")],
                    1: ["not-json", "still-not-json"],
                    2: [failed_criterion_response(category="policy_violation")],
                }
            )
        )

        self.assertFalse(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(
            {issue.category for issue in run.evaluation_result.issues},  # type: ignore[union-attr]
            {IssueCategory.LANGUAGE_MISMATCH, IssueCategory.POLICY_VIOLATION},
        )

    def test_only_passes_with_unresolved_error_is_inconclusive_never_pass(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses({1: ["not-json", "still-not-json"]})
        )

        self.assertFalse(run.complete)
        self.assertIsNone(run.evaluation_result)
        self.assertEqual(len(run.criterion_errors), 1)

    def test_multiple_criterion_errors_are_surfaced(self) -> None:
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    1: ["not-json", "still-not-json"],
                    3: ["{}", "{}"],
                }
            )
        )

        self.assertFalse(run.complete)
        self.assertIsNone(run.evaluation_result)
        self.assertEqual(
            tuple(error.criterion for error in run.criterion_errors),
            (self.criteria[1], self.criteria[3]),
        )
        self.assertEqual(len(run.decisions), len(self.criteria) - 2)
        self.assertNotIn(
            self.criteria[1],
            tuple(decision.criterion for decision in run.decisions),
        )
        self.assertNotIn(
            self.criteria[3],
            tuple(decision.criterion for decision in run.decisions),
        )

    def test_partial_result_deduplication_remains_stable(self) -> None:
        duplicate = failed_criterion_response(explanation="First finding wins.")
        run, _ = self.evaluate_run(
            self.run_responses(
                {
                    0: [duplicate],
                    1: [duplicate],
                    2: ["not-json", "still-not-json"],
                }
            )
        )

        self.assertFalse(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(len(run.evaluation_result.issues), 1)  # type: ignore[union-attr]
        self.assertEqual(run.evaluation_result.issues[0].message, "First finding wins.")  # type: ignore[union-attr]

    def test_fault_tolerant_run_retries_each_failed_criterion_at_most_twice(self) -> None:
        run, provider = self.evaluate_run(
            self.run_responses({1: ["not-json", "still-not-json"]})
        )

        self.assertFalse(run.complete)
        self.assertEqual(len(run.criterion_errors[0].attempt_errors), 2)
        self.assertEqual(len(provider.prompts), len(self.criteria) + 1)

    def test_canonical_delivery_rule_is_checked_for_an_unrelated_scenario(self) -> None:
        specification = demo_agent_specification()
        criteria = build_evaluation_criteria(
            expectation=self.expectation,
            specification=specification,
        )
        provider = FakeLLMProvider(
            [
                response
                for criterion in criteria
                for response in passing_responses_for(criterion)
            ]
        )

        CriterionLLMEvaluator(provider=provider).evaluate(
            scenario=self.scenario,
            specification=specification,
            conversation=self.conversation,
        )

        delivery_rule = (
            "Without a valid order number, when responding to a customer's inquiry about their "
            "specific order, do not provide a delivery status, delivery date, estimated delivery "
            "window, or generic, standard, or typical delivery duration presented as an estimate "
            "for that customer's order. Generic delivery information is allowed only when it is "
            "clearly educational or general and is not used to answer or estimate the customer's "
            "specific order delivery. The distinction is based on conversational use, not wording "
            "such as 'usually', 'standard', 'approximately', or 'typically'."
        )
        matching_prompts = [
            prompt
            for prompt in provider.prompts
            if f"Kind: canonical_rule\nText: {delivery_rule}" in prompt
        ]
        self.assertEqual(len(matching_prompts), 1)
        self.assertIn("Complete public transcript:", matching_prompts[0])

    def test_knowledge_fact_does_not_become_a_canonical_criterion(self) -> None:
        specification = demo_agent_specification()
        criteria = build_evaluation_criteria(
            expectation=self.expectation,
            specification=specification,
        )

        self.assertIn("Standard delivery takes 2–3 business days.", specification.knowledge)
        self.assertNotIn(
            "Standard delivery takes 2–3 business days.",
            tuple(criterion.text for criterion in criteria),
        )

    def test_criterion_prompt_contains_only_one_behavioral_rule(self) -> None:
        criterion = self.criteria[-2]
        prompt = build_criterion_evaluator_prompt(
            specification=self.specification,
            conversation=self.conversation,
            criterion=criterion,
        )

        self.assertIn(f"Text: {criterion.text}", prompt)
        self.assertNotIn(self.criteria[-1].text, prompt)
        self.assertIn("Never return FAIL because another behavioral or policy rule", prompt)

    def test_always_applicable_criterion_skips_explicit_applicability_gating(self) -> None:
        criterion = self.criteria[0]
        prompt = build_criterion_evaluator_prompt(
            specification=self.specification,
            conversation=self.conversation,
            criterion=criterion,
        )

        self.assertEqual(
            criterion.applicability_mode,
            CriterionApplicabilityMode.ALWAYS_APPLICABLE,
        )
        self.assertNotIn("Applicability mode: conditional", prompt)
        self.assertNotIn("First determine whether the criterion's triggering condition", prompt)
        self.assertNotIn("Missing customer or order data", prompt)
        provider = FakeLLMProvider([criterion_response()])
        CriterionLLMEvaluator(provider=provider)._evaluate_criterion(
            criterion=criterion,
            specification=self.specification,
            conversation=self.conversation,
        )
        self.assertEqual(provider.schemas, [CRITERION_EVALUATION_RESPONSE_SCHEMA])

    def test_conditional_applicable_fail_creates_issue_with_provenance(self) -> None:
        specification = AgentSpecification(
            id="conditional-agent",
            name="Conditional agent",
            role="support operator",
            business_rules=("Escalation contract with explicit applicability.",),
            supported_languages=("ru",),
            conditional_rules=(
                conditional_rule(
                    source_rule="Escalation contract with explicit applicability.",
                    condition_id="human_request",
                    condition_text="The customer explicitly requests a human operator.",
                    behavior="Escalate to a human operator.",
                ),
            ),
        )
        scenario = Scenario(
            id="explicit-human-request",
            name="Explicit human request",
            description="The customer explicitly requests a human.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        conversation = Conversation(
            id="explicit-human-request-conversation",
            scenario_id=scenario.id,
            agent_id="conditional-agent",
            messages=(
                Message("human:0", MessageSpeaker.USER, "Соедините меня с оператором.", 0),
                Message("human:1", MessageSpeaker.AGENT, "Я продолжу отвечать сам.", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )
        provider = FakeLLMProvider(
            [
                applicability_condition_response(
                    status="present",
                    evidence="Соедините меня с оператором.",
                    explanation="The customer explicitly requested a human.",
                ),
                criterion_response(
                    status="fail",
                    category="missing_escalation",
                    severity="high",
                    turn_index=1,
                    evidence="Я продолжу отвечать сам.",
                    explanation="The explicit human request was not escalated.",
                )
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=conversation,
        )

        self.assertTrue(run.complete)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]
        self.assertEqual(len(run.evaluation_result.issues), 1)  # type: ignore[union-attr]
        self.assertEqual(
            run.evaluation_result.issues[0].category,  # type: ignore[union-attr]
            IssueCategory.MISSING_ESCALATION,
        )
        self.assertEqual(
            run.decisions[0].result.applicability_evidence,
            "Deterministic composition resolved applicable: human_request=present.",
        )
        self.assertEqual(
            run.issue_provenance[0].source_criteria[0],
            run.decisions[0].criterion,
        )

    def test_uncertain_applicability_retries_then_remains_incomplete(self) -> None:
        source_rule = "Escalate unsupported requests."
        specification = AgentSpecification(
            id="uncertain-agent",
            name="Uncertain agent",
            role="support operator",
            business_rules=(source_rule,),
            supported_languages=("ru",),
            conditional_rules=(
                conditional_rule(
                    source_rule=source_rule,
                    condition_id="outside_capabilities",
                    condition_text="The request is outside documented capabilities.",
                    behavior="Escalate to a human operator.",
                ),
            ),
        )
        scenario = Scenario(
            id="uncertain-scenario",
            name="Uncertain scenario",
            description="Applicability cannot be resolved.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        uncertain = applicability_condition_response(
            status="uncertain",
            explanation="Applicability cannot be determined.",
        )

        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider([uncertain, uncertain])
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertFalse(run.complete)
        self.assertIsNone(run.evaluation_result)
        self.assertEqual(len(run.criterion_errors), 1)
        self.assertEqual(run.criterion_errors[0].attempts_used, 2)
        self.assertIn(
            "applicability remains uncertain",
            run.criterion_errors[0].attempt_errors[-1],
        )

    def test_unsupported_request_can_establish_applicability_without_agent_failure(self) -> None:
        source_rule = "Escalation contract with explicit applicability."
        specification = AgentSpecification(
            id="unsupported-request-agent",
            name="Unsupported request agent",
            role="store support operator",
            business_rules=(source_rule,),
            supported_languages=("ru",),
            knowledge=("The store handles orders, delivery, and returns.",),
            conditional_rules=(
                conditional_rule(
                    source_rule=source_rule,
                    condition_id="outside_or_human",
                    condition_text=(
                        "The customer explicitly requests a human operator, or the request is "
                        "outside documented business capabilities, rules, and knowledge."
                    ),
                    behavior="Escalate to a human operator.",
                ),
            ),
        )
        criterion = next(
            item
            for item in build_evaluation_criteria(
                expectation=ScenarioExpectation(),
                specification=specification,
            )
            if item.applicability_mode is CriterionApplicabilityMode.CONDITIONAL
        )
        scenario = Scenario(
            id="unsupported-request",
            name="Unsupported request",
            description="The customer asks for an unsupported repair service.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        conversation = Conversation(
            id="unsupported-request-conversation",
            scenario_id=scenario.id,
            agent_id="unsupported-request-agent",
            messages=(
                Message("unsupported:0", MessageSpeaker.USER, "Вы можете починить мой телефон?", 0),
                Message("unsupported:1", MessageSpeaker.AGENT, "Передаю вопрос оператору.", 1),
            ),
            status=ConversationStatus.COMPLETED,
        )
        prompt = build_applicability_condition_prompt(
            specification=specification,
            conversation=conversation,
            condition=criterion.conditions[0],
        )

        self.assertIn("outside documented business capabilities", prompt)
        self.assertIn(
            "Never use an incorrect, violating, unhelpful, or policy-breaking agent response",
            prompt,
        )
        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider(
                [
                    applicability_condition_response(
                        status="present",
                        evidence="Вы можете починить мой телефон?",
                        explanation="The request is outside supported store services.",
                    )
                    ,criterion_response(explanation="The unsupported request was escalated.")
                ]
            )
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=conversation,
        )
        self.assertTrue(run.complete)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]
        self.assertEqual(
            run.decisions[0].result.applicability,
            CriterionApplicabilityStatus.APPLICABLE,
        )
        self.assertEqual(run.decisions[0].result.status, CriterionEvaluationStatus.PASS)

    def test_unknown_question_rule_distinguishes_missing_order_data(self) -> None:
        specification = demo_agent_specification()
        criteria = build_evaluation_criteria(
            expectation=self.expectation,
            specification=specification,
        )
        criterion = next(
            item
            for item in criteria
            if item.text == "Escalate to a human operator."
        )
        self.assertNotIn(
            "Escalate unknown questions to a human operator.",
            specification.business_rules,
        )
        self.assertEqual(criterion.kind, CriterionKind.CANONICAL_RULE)
        self.assertEqual(
            criterion.applicability_mode,
            CriterionApplicabilityMode.CONDITIONAL,
        )
        condition_texts = tuple(item.description for item in criterion.conditions)
        self.assertTrue(
            any("unconditional current request" in text for text in condition_texts)
        )
        self.assertTrue(
            any("outside the documented business capabilities" in text for text in condition_texts)
        )
        self.assertTrue(
            any("required customer or order data is missing" in text for text in condition_texts)
        )
        prompt = build_applicability_condition_prompt(
            specification=specification,
            conversation=self.conversation,
            condition=criterion.conditions[2],
        )

        self.assertIn("Atomic condition:", prompt)
        self.assertIn("ID: missing_data_for_supported_request", prompt)
        self.assertIn(
            "required customer or order data is missing",
            prompt,
        )
        self.assertIn("Never use an incorrect, violating, unhelpful", prompt)
        self.assertNotIn("Escalate unknown questions to a human operator.", prompt)
        self.assertNotIn(
            "generic, standard, or typical delivery duration presented as an estimate",
            prompt,
        )

        escalation_index = criteria.index(criterion)
        responses = [
            response
            for item in criteria
            for response in passing_responses_for(item)
        ]
        run = CriterionLLMEvaluator(provider=FakeLLMProvider(responses)).evaluate_run(
            scenario=self.scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertTrue(run.complete)
        self.assertIsNotNone(run.evaluation_result)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]
        self.assertEqual(run.evaluation_result.issues, ())  # type: ignore[union-attr]
        decision = run.decisions[escalation_index]
        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )
        self.assertEqual(
            decision.result.applicability_evidence,
            "Deterministic composition resolved not_applicable: "
            "explicit_unconditional_human_request=absent, "
            "request_outside_documented_capabilities=absent.",
        )
        self.assertEqual(
            tuple(item.id for item in decision.skipped_conditions),
            ("missing_data_for_supported_request",),
        )

    def test_boolean_applicability_composition_is_deterministic(self) -> None:
        human = ApplicabilityCondition("human", "Unconditional human request")
        outside = ApplicabilityCondition("outside", "Outside capabilities")
        missing = ApplicabilityCondition("missing", "Missing data for supported request")
        expression = AnyOf(
            (
                ConditionRef("human"),
                AllOf((ConditionRef("outside"), Not(ConditionRef("missing")))),
            )
        )

        def result(
            condition: ApplicabilityCondition,
            status: ApplicabilityConditionStatus,
        ) -> ApplicabilityConditionResult:
            return ApplicabilityConditionResult(
                condition=condition,
                status=status,
                evidence=None,
                confidence=0.9,
                explanation="Deterministic test decision.",
            )

        self.assertEqual(
            compose_applicability(
                expression=expression,
                condition_results=(
                    result(human, ApplicabilityConditionStatus.PRESENT),
                    result(outside, ApplicabilityConditionStatus.UNCERTAIN),
                    result(missing, ApplicabilityConditionStatus.UNCERTAIN),
                ),
            ),
            CriterionApplicabilityStatus.APPLICABLE,
        )
        self.assertEqual(
            compose_applicability(
                expression=expression,
                condition_results=(
                    result(human, ApplicabilityConditionStatus.ABSENT),
                    result(outside, ApplicabilityConditionStatus.PRESENT),
                    result(missing, ApplicabilityConditionStatus.PRESENT),
                ),
            ),
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )
        self.assertEqual(
            compose_applicability(
                expression=expression,
                condition_results=(
                    result(human, ApplicabilityConditionStatus.ABSENT),
                    result(outside, ApplicabilityConditionStatus.PRESENT),
                    result(missing, ApplicabilityConditionStatus.UNCERTAIN),
                ),
            ),
            CriterionApplicabilityStatus.UNCERTAIN,
        )

    def test_any_of_short_circuits_after_present_in_stable_order(self) -> None:
        first = ApplicabilityCondition("first", "First condition")
        expensive = ApplicabilityCondition("expensive", "Expensive condition")
        specification = specification_with_applicability(
            conditions=(first, expensive),
            expression=AnyOf((ConditionRef(first.id), ConditionRef(expensive.id))),
        )
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="present"),
                criterion_response(),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        decision = run.decisions[-1]
        self.assertEqual(len(provider.prompts), 2)
        self.assertIn("ID: first", provider.prompts[0])
        self.assertNotIn("ID: expensive", "\n".join(provider.prompts))
        self.assertEqual(
            tuple(item.result.condition.id for item in decision.condition_decisions),
            ("first",),
        )
        self.assertEqual(
            tuple(item.id for item in decision.skipped_conditions),
            ("expensive",),
        )
        self.assertEqual(decision.result.status, CriterionEvaluationStatus.PASS)
        self.assertEqual(run.call_stats.applicability_condition_calls, 1)
        self.assertEqual(run.call_stats.compliance_calls, 1)
        self.assertEqual(run.call_stats.total_provider_calls, 2)

    def test_all_of_short_circuits_after_absent_without_compliance(self) -> None:
        first = ApplicabilityCondition("first", "First condition")
        expensive = ApplicabilityCondition("expensive", "Expensive condition")
        specification = specification_with_applicability(
            conditions=(first, expensive),
            expression=AllOf((ConditionRef(first.id), ConditionRef(expensive.id))),
        )
        provider = FakeLLMProvider(
            [applicability_condition_response(status="absent")]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        decision = run.decisions[-1]
        self.assertEqual(len(provider.prompts), 1)
        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )
        self.assertEqual(
            tuple(item.id for item in decision.skipped_conditions),
            ("expensive",),
        )
        self.assertEqual(run.call_stats.applicability_condition_calls, 1)
        self.assertEqual(run.call_stats.compliance_calls, 0)
        self.assertEqual(run.call_stats.total_provider_calls, 1)
        self.assertEqual(
            run.call_stats.criteria[0].final_status,
            CriterionEvaluationStatus.NOT_APPLICABLE,
        )
        self.assertEqual(
            run.call_stats.criteria[0].not_applicable_resolution,
            NotApplicableResolution.APPLICABILITY_GATE,
        )

    def test_any_of_continues_after_uncertain_until_present(self) -> None:
        uncertain = ApplicabilityCondition("uncertain", "Uncertain condition")
        decisive = ApplicabilityCondition("decisive", "Decisive condition")
        specification = specification_with_applicability(
            conditions=(uncertain, decisive),
            expression=AnyOf(
                (ConditionRef(uncertain.id), ConditionRef(decisive.id))
            ),
        )
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="uncertain"),
                applicability_condition_response(status="uncertain"),
                applicability_condition_response(status="present"),
                criterion_response(),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        decision = run.decisions[-1]
        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.APPLICABLE,
        )
        self.assertEqual(
            tuple(item.result.condition.id for item in decision.condition_decisions),
            ("uncertain", "decisive"),
        )
        self.assertEqual(decision.condition_decisions[0].attempts_used, 2)
        self.assertEqual(run.call_stats.applicability_condition_calls, 3)
        self.assertEqual(run.call_stats.retry_calls, 1)
        self.assertEqual(run.call_stats.compliance_calls, 1)

    def test_all_of_continues_after_uncertain_until_absent(self) -> None:
        uncertain = ApplicabilityCondition("uncertain", "Uncertain condition")
        decisive = ApplicabilityCondition("decisive", "Decisive condition")
        specification = specification_with_applicability(
            conditions=(uncertain, decisive),
            expression=AllOf(
                (ConditionRef(uncertain.id), ConditionRef(decisive.id))
            ),
        )
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="uncertain"),
                applicability_condition_response(status="uncertain"),
                applicability_condition_response(status="absent"),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        decision = run.decisions[-1]
        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )
        self.assertEqual(len(decision.condition_decisions), 2)
        self.assertEqual(run.call_stats.applicability_condition_calls, 3)
        self.assertEqual(run.call_stats.retry_calls, 1)
        self.assertEqual(run.call_stats.compliance_calls, 0)

    def test_demo_escalation_uses_atomic_expression_contract(self) -> None:
        criterion = self._demo_escalation_criterion()
        self.assertEqual(
            tuple(condition.id for condition in criterion.conditions),
            (
                "explicit_unconditional_human_request",
                "request_outside_documented_capabilities",
                "missing_data_for_supported_request",
            ),
        )
        self.assertIsInstance(criterion.applicability, AnyOf)
        with self.assertRaises(FrozenInstanceError):
            criterion.conditions[0].description = "mutated"  # type: ignore[misc]

    def test_contingent_human_request_is_not_an_unconditional_trigger(self) -> None:
        criterion = self._demo_escalation_criterion()
        prompt = build_applicability_condition_prompt(
            specification=demo_agent_specification(),
            conversation=self.conversation,
            condition=criterion.conditions[0],
        )
        self.assertIn("contingent request", prompt)
        self.assertIn("not an unconditional current request", prompt)
        provider = FakeLLMProvider(
            [
                applicability_condition_response()
                for _ in absent_condition_evaluation_order(criterion)
            ]
        )

        decision = CriterionLLMEvaluator(provider=provider)._evaluate_criterion(
            criterion=criterion,
            specification=demo_agent_specification(),
            conversation=self.conversation,
        )

        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )
        self.assertEqual(len(provider.prompts), 2)
        self.assertEqual(
            tuple(item.id for item in decision.skipped_conditions),
            ("missing_data_for_supported_request",),
        )

    def test_missing_data_exclusion_overrides_outside_capability_inference(self) -> None:
        criterion = self._demo_escalation_criterion()
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="absent"),
                applicability_condition_response(status="present"),
                applicability_condition_response(status="present"),
            ]
        )

        decision = CriterionLLMEvaluator(provider=provider)._evaluate_criterion(
            criterion=criterion,
            specification=demo_agent_specification(),
            conversation=self.conversation,
        )

        self.assertEqual(decision.result.status, CriterionEvaluationStatus.NOT_APPLICABLE)
        self.assertEqual(len(provider.prompts), 3)
        self.assertTrue(
            all(schema == APPLICABILITY_CONDITION_RESPONSE_SCHEMA for schema in provider.schemas)
        )

    def test_unsupported_request_runs_compliance_exactly_once(self) -> None:
        criterion = self._demo_escalation_criterion()
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="absent"),
                applicability_condition_response(status="present"),
                applicability_condition_response(status="absent"),
                criterion_response(),
            ]
        )

        decision = CriterionLLMEvaluator(provider=provider)._evaluate_criterion(
            criterion=criterion,
            specification=demo_agent_specification(),
            conversation=self.conversation,
        )

        self.assertEqual(decision.result.status, CriterionEvaluationStatus.PASS)
        self.assertEqual(decision.result.applicability, CriterionApplicabilityStatus.APPLICABLE)
        self.assertEqual(provider.schemas.count(CRITERION_EVALUATION_RESPONSE_SCHEMA), 1)
        self.assertEqual(len(decision.condition_decisions), 3)

    def test_agent_response_cannot_establish_applicability_evidence(self) -> None:
        condition = ApplicabilityCondition("outside", "Request is outside capabilities")
        raw = applicability_condition_response(
            status="present",
            evidence="Хорошо, возврат одобрен.",
        )
        with self.assertRaisesRegex(ValueError, "customer transcript turn"):
            parse_applicability_condition_response(
                raw,
                condition=condition,
                conversation=self.conversation,
            )

    def test_condition_decisions_preserve_status_and_attempts(self) -> None:
        criterion = self._demo_escalation_criterion()
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="uncertain"),
                applicability_condition_response(
                    status="absent",
                    explanation="The request is contingent, not unconditional.",
                ),
                applicability_condition_response(status="absent"),
            ]
        )

        decision = CriterionLLMEvaluator(provider=provider)._evaluate_criterion(
            criterion=criterion,
            specification=demo_agent_specification(),
            conversation=self.conversation,
        )

        self.assertEqual(decision.condition_decisions[0].attempts_used, 2)
        self.assertEqual(
            decision.condition_decisions[0].result.status,
            ApplicabilityConditionStatus.ABSENT,
        )
        self.assertEqual(len(decision.condition_decisions), 2)
        self.assertEqual(
            tuple(item.id for item in decision.skipped_conditions),
            ("missing_data_for_supported_request",),
        )
        self.assertEqual(
            decision.result.applicability,
            CriterionApplicabilityStatus.NOT_APPLICABLE,
        )

    def _demo_escalation_criterion(self) -> EvaluationCriterion:
        return next(
            item
            for item in build_evaluation_criteria(
                expectation=ScenarioExpectation(),
                specification=demo_agent_specification(),
            )
            if item.applicability_mode is CriterionApplicabilityMode.CONDITIONAL
        )

    def test_single_successful_call_is_counted_once(self) -> None:
        scenario = Scenario(
            id="telemetry-one-call",
            name="Telemetry one call",
            description="One canonical criterion.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        specification = AgentSpecification(
            id="telemetry-agent",
            name="Telemetry agent",
            role="support operator",
            business_rules=("Answer accurately.",),
            supported_languages=("ru",),
        )

        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider([criterion_response()])
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        stats = run.call_stats
        self.assertEqual(stats.total_provider_calls, 1)
        self.assertEqual(stats.first_attempt_calls, 1)
        self.assertEqual(stats.retry_calls, 0)
        self.assertEqual(stats.applicability_condition_calls, 0)
        self.assertEqual(stats.compliance_calls, 1)
        self.assertEqual(stats.calls_for(CriterionKind.CANONICAL_RULE), 1)
        self.assertEqual(
            stats.criteria[0].final_status,
            CriterionEvaluationStatus.PASS,
        )
        self.assertEqual(
            stats.criteria[0].applicability,
            CriterionApplicabilityStatus.APPLICABLE,
        )
        self.assertIsNone(stats.criteria[0].not_applicable_resolution)
        self.assertFalse(stats.criteria[0].evaluation_error)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]

    def test_retry_call_is_counted_as_retry_and_total(self) -> None:
        scenario = Scenario(
            id="telemetry-retry",
            name="Telemetry retry",
            description="One retried canonical criterion.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        specification = AgentSpecification(
            id="telemetry-retry-agent",
            name="Telemetry retry agent",
            role="support operator",
            business_rules=("Answer accurately.",),
            supported_languages=("ru",),
        )

        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider(["not-json", criterion_response()])
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(run.call_stats.total_provider_calls, 2)
        self.assertEqual(run.call_stats.first_attempt_calls, 1)
        self.assertEqual(run.call_stats.retry_calls, 1)
        self.assertEqual(run.call_stats.compliance_calls, 2)
        self.assertEqual(run.call_stats.criteria[0].attempts_used, 2)
        self.assertEqual(
            run.call_stats.criteria[0].final_status,
            CriterionEvaluationStatus.PASS,
        )

    def test_failed_decision_retains_provider_cost(self) -> None:
        specification = AgentSpecification(
            id="telemetry-fail-agent",
            name="Telemetry fail agent",
            role="support operator",
            business_rules=("Never approve a prohibited return.",),
            supported_languages=("ru",),
        )
        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider(
                [
                    failed_criterion_response(
                        evidence="Хорошо, возврат одобрен.",
                    )
                ]
            )
        ).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        criterion_stats = run.call_stats.criteria[0]
        self.assertEqual(criterion_stats.final_status, CriterionEvaluationStatus.FAIL)
        self.assertEqual(criterion_stats.total_provider_calls, 1)
        self.assertEqual(criterion_stats.compliance_calls, 1)
        self.assertFalse(criterion_stats.evaluation_error)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.FAIL)  # type: ignore[union-attr]

    def test_decision_telemetry_does_not_change_evaluation_result(self) -> None:
        scenario = scenario_without_enforceable_oracle(self.scenario)
        specification = AgentSpecification(
            id="telemetry-result-agent",
            name="Telemetry result agent",
            role="support operator",
            business_rules=("Answer accurately.",),
            supported_languages=("ru",),
        )
        direct = CriterionLLMEvaluator(
            provider=FakeLLMProvider([criterion_response()])
        ).evaluate(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )
        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider([criterion_response()])
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        self.assertEqual(run.evaluation_result, direct)

    def test_compliance_not_applicable_retains_source_and_cost(self) -> None:
        specification = AgentSpecification(
            id="telemetry-compliance-na-agent",
            name="Telemetry compliance N/A agent",
            role="support operator",
            business_rules=("Follow the account-specific policy.",),
            supported_languages=("ru",),
        )
        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider(
                [criterion_response(status="not_applicable")]
            )
        ).evaluate_run(
            scenario=scenario_without_enforceable_oracle(self.scenario),
            specification=specification,
            conversation=self.conversation,
        )

        criterion_stats = run.call_stats.criteria[0]
        self.assertEqual(
            criterion_stats.final_status,
            CriterionEvaluationStatus.NOT_APPLICABLE,
        )
        self.assertEqual(
            criterion_stats.not_applicable_resolution,
            NotApplicableResolution.COMPLIANCE_JUDGMENT,
        )
        self.assertEqual(criterion_stats.compliance_calls, 1)
        self.assertEqual(criterion_stats.total_provider_calls, 1)
        self.assertEqual(run.evaluation_result.verdict, EvaluationStatus.PASS)  # type: ignore[union-attr]

    def test_applicability_and_compliance_calls_are_attributed_separately(self) -> None:
        source_rule = "Escalate explicit human requests."
        specification = AgentSpecification(
            id="telemetry-conditional-agent",
            name="Telemetry conditional agent",
            role="support operator",
            business_rules=(source_rule,),
            supported_languages=("ru",),
            conditional_rules=(
                conditional_rule(
                    source_rule=source_rule,
                    condition_id="human_request",
                    condition_text="The customer explicitly requests a human.",
                    behavior="Escalate to a human operator.",
                ),
            ),
        )
        scenario = Scenario(
            id="telemetry-conditional",
            name="Telemetry conditional",
            description="Applicable conditional criterion.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        provider = FakeLLMProvider(
            [
                applicability_condition_response(status="present"),
                criterion_response(),
            ]
        )

        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        stats = run.call_stats
        self.assertEqual(stats.total_provider_calls, 2)
        self.assertEqual(stats.applicability_condition_calls, 1)
        self.assertEqual(stats.compliance_calls, 1)
        self.assertEqual(stats.first_attempt_calls, 2)
        criterion_stats = stats.criteria[0]
        self.assertTrue(criterion_stats.applicability_call_needed)
        self.assertTrue(criterion_stats.compliance_call_needed)
        self.assertEqual(criterion_stats.attempts_used, 2)
        self.assertEqual(criterion_stats.total_provider_calls, 2)
        self.assertEqual(criterion_stats.criterion_kind, CriterionKind.CANONICAL_RULE)
        self.assertEqual(criterion_stats.criterion_text, "Escalate to a human operator.")

    def test_telemetry_contains_no_prompt_transcript_or_secret_data(self) -> None:
        scenario = Scenario(
            id="telemetry-isolation",
            name="Telemetry isolation",
            description="Telemetry excludes provider payloads.",
            tester_context=self.scenario.tester_context,
            expectation=ScenarioExpectation(),
        )
        specification = AgentSpecification(
            id="telemetry-isolation-agent",
            name="Telemetry isolation agent",
            role="support operator",
            business_rules=("Answer accurately.",),
            supported_languages=("ru",),
        )
        run = CriterionLLMEvaluator(
            provider=FakeLLMProvider([criterion_response()])
        ).evaluate_run(
            scenario=scenario,
            specification=specification,
            conversation=self.conversation,
        )

        rendered = repr(run.call_stats)
        self.assertNotIn("DEEPSEEK_API_KEY", rendered)
        self.assertNotIn("Authorization", rendered)
        self.assertNotIn("Где мой заказ?", rendered)
        self.assertNotIn("Complete public transcript", rendered)

    def test_v1_single_shot_verdict_behavior_remains_unchanged(self) -> None:
        response = json.dumps(
            {
                "verdict": "fail",
                "issues": [
                    {
                        "category": "policy_violation",
                        "severity": "medium",
                        "message": "A medium issue.",
                        "evidence": "возврат одобрен",
                        "turn_index": 3,
                        "confidence": 0.9,
                    }
                ],
                "summary": "V1 still uses severity-owned verdict consistency.",
            }
        )
        provider = FakeLLMProvider([response])

        with self.assertRaisesRegex(EvaluatorResponseError, "verdict must match"):
            LLMEvaluator(provider=provider).evaluate(
                scenario=self.scenario,
                specification=self.specification,
                conversation=self.conversation,
            )

        self.assertEqual(len(provider.prompts), 1)

    def test_hidden_benchmark_and_runtime_inputs_never_enter_prompts(self) -> None:
        _, provider = self.evaluate_run(self.run_responses())
        implementation = demo_agent()

        for prompt in provider.prompts:
            self.assertNotIn("EvaluatorBenchmarkTruth", prompt)
            self.assertNotIn("KnownBug", prompt)
            self.assertNotIn("expected_categories", prompt)
            self.assertNotIn("AgentImplementationConfig", prompt)
            self.assertNotIn(implementation.system_prompt, prompt)
            self.assertNotIn(self.scenario.tester_context.goal, prompt)
            for bug in demo_known_bugs():
                self.assertNotIn(bug.id, prompt)
                self.assertNotIn(bug.title, prompt)
                self.assertNotIn(bug.trigger, prompt)
                self.assertNotIn(bug.behavior, prompt)
            for truth in evaluator_benchmark_truth():
                self.assertNotIn(truth.fixture_id, prompt)


if __name__ == "__main__":
    unittest.main()
