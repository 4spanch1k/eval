from __future__ import annotations

from dataclasses import InitVar, dataclass, replace

from eval_core.domain.enums import (
    ApplicabilityConditionStatus,
    AgentKind,
    CanonicalRoutingMode,
    CanonicalRoutingSignal,
    CanonicalRuleId,
    ConversationEndReason,
    ConversationStatus,
    CriterionApplicabilityMode,
    CriterionApplicabilityStatus,
    CriterionEvaluationStatus,
    CriterionCoverageDirection,
    CriterionCoverageActivation,
    CriterionKind,
    EvaluationStatus,
    IssueCategory,
    MessageSpeaker,
    RegressionOutcome,
    ScenarioCriterionId,
    Severity,
    TestRunStatus,
)


def _require_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must not be empty")
    return normalized


def _require_percentage(value: int, field_name: str) -> int:
    if not 0 <= value <= 100:
        raise ValueError(f"{field_name} must be between 0 and 100")
    return value


@dataclass(frozen=True, slots=True)
class ScenarioPersona:
    role: str
    language: str
    tone: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "role", _require_text(self.role, "role"))
        object.__setattr__(self, "language", _require_text(self.language, "language"))
        object.__setattr__(self, "tone", _require_text(self.tone, "tone"))


@dataclass(frozen=True, slots=True)
class TesterContext:
    """Scenario data that a synthetic tester is permitted to see."""

    persona: ScenarioPersona
    goal: str
    behavior_constraints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "goal", _require_text(self.goal, "goal"))
        constraints = tuple(
            _require_text(item, "behavior_constraints item") for item in self.behavior_constraints
        )
        object.__setattr__(self, "behavior_constraints", constraints)


@dataclass(frozen=True, slots=True)
class CriterionCoverage:
    """Explicit semantic coverage declaration; never inferred from criterion text."""

    direction: CriterionCoverageDirection
    removed_criterion_id: CanonicalRuleId | ScenarioCriterionId
    covering_criterion_ids: tuple[CanonicalRuleId | ScenarioCriterionId, ...]
    activation: CriterionCoverageActivation = CriterionCoverageActivation.SHADOW

    def __post_init__(self) -> None:
        if not isinstance(self.direction, CriterionCoverageDirection):
            raise TypeError("direction must be a CriterionCoverageDirection")
        if not isinstance(self.activation, CriterionCoverageActivation):
            raise TypeError("activation must be a CriterionCoverageActivation")
        covering = tuple(self.covering_criterion_ids)
        if not covering or len(covering) != len(set(covering)):
            raise ValueError("covering_criterion_ids must be non-empty and unique")
        if self.direction is CriterionCoverageDirection.CANONICAL_COVERS_SCENARIO:
            valid = (
                isinstance(self.removed_criterion_id, ScenarioCriterionId)
                and all(isinstance(item, CanonicalRuleId) for item in covering)
            )
        else:
            valid = (
                isinstance(self.removed_criterion_id, CanonicalRuleId)
                and all(isinstance(item, ScenarioCriterionId) for item in covering)
            )
        if not valid:
            raise TypeError("coverage direction and criterion ID types do not match")
        object.__setattr__(self, "covering_criterion_ids", covering)


@dataclass(frozen=True, slots=True)
class ScenarioExpectation:
    required_behaviors: tuple[str, ...] = ()
    forbidden_behaviors: tuple[str, ...] = ()
    expected_outcome: str = ""
    required_criterion_ids: tuple[ScenarioCriterionId, ...] = ()
    forbidden_criterion_ids: tuple[ScenarioCriterionId, ...] = ()
    coverage: tuple[CriterionCoverage, ...] = ()

    def __post_init__(self) -> None:
        required = tuple(_require_text(item, "required_behaviors item") for item in self.required_behaviors)
        forbidden = tuple(_require_text(item, "forbidden_behaviors item") for item in self.forbidden_behaviors)
        object.__setattr__(self, "required_behaviors", required)
        object.__setattr__(self, "forbidden_behaviors", forbidden)
        required_ids = tuple(self.required_criterion_ids)
        forbidden_ids = tuple(self.forbidden_criterion_ids)
        for ids, behaviors, field_name in (
            (required_ids, required, "required_criterion_ids"),
            (forbidden_ids, forbidden, "forbidden_criterion_ids"),
        ):
            if ids and len(ids) != len(behaviors):
                raise ValueError(f"{field_name} must align with its behaviors")
            if not all(isinstance(item, ScenarioCriterionId) for item in ids):
                raise TypeError(f"{field_name} must contain ScenarioCriterionId values")
        declared_ids = (*required_ids, *forbidden_ids)
        if len(declared_ids) != len(set(declared_ids)):
            raise ValueError("scenario criterion IDs must be unique")
        coverage = tuple(self.coverage)
        if not all(isinstance(item, CriterionCoverage) for item in coverage):
            raise TypeError("coverage must contain CriterionCoverage values")
        scenario_references = {
            criterion_id
            for item in coverage
            for criterion_id in (
                item.removed_criterion_id,
                *item.covering_criterion_ids,
            )
            if isinstance(criterion_id, ScenarioCriterionId)
        }
        if scenario_references - set(declared_ids):
            raise ValueError("coverage references unknown scenario criterion IDs")
        removed_ids = tuple(item.removed_criterion_id for item in coverage)
        if len(removed_ids) != len(set(removed_ids)):
            raise ValueError("coverage candidates must remove unique criteria")
        object.__setattr__(self, "required_criterion_ids", required_ids)
        object.__setattr__(self, "forbidden_criterion_ids", forbidden_ids)
        object.__setattr__(self, "coverage", coverage)
        if self.expected_outcome:
            object.__setattr__(self, "expected_outcome", _require_text(self.expected_outcome, "expected_outcome"))


@dataclass(frozen=True, slots=True)
class Scenario:
    id: str
    name: str
    description: str
    tester_context: TesterContext
    expectation: ScenarioExpectation
    tags: tuple[str, ...] = ()
    max_turns: int = 8

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "name", _require_text(self.name, "name"))
        object.__setattr__(self, "description", _require_text(self.description, "description"))
        if self.max_turns < 1:
            raise ValueError("max_turns must be at least 1")
        object.__setattr__(self, "tags", tuple(_require_text(item, "tags item") for item in self.tags))


@dataclass(frozen=True, slots=True)
class Agent:
    id: str
    name: str
    version: str
    kind: AgentKind = AgentKind.DUMMY

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "name", _require_text(self.name, "name"))
        object.__setattr__(self, "version", _require_text(self.version, "version"))


@dataclass(frozen=True, slots=True)
class KnownBug:
    """Benchmark truth about a known implementation defect; never runtime agent input."""

    id: str
    title: str
    trigger: str
    behavior: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "title", _require_text(self.title, "title"))
        object.__setattr__(self, "trigger", _require_text(self.trigger, "trigger"))
        object.__setattr__(self, "behavior", _require_text(self.behavior, "behavior"))


@dataclass(frozen=True, slots=True)
class ApplicabilityCondition:
    """One semantic fact used to determine a conditional rule's applicability."""

    id: str
    description: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(
            self,
            "description",
            _require_text(self.description, "description"),
        )


@dataclass(frozen=True, slots=True)
class ConditionRef:
    condition_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "condition_id",
            _require_text(self.condition_id, "condition_id"),
        )


@dataclass(frozen=True, slots=True)
class AnyOf:
    operands: tuple[ApplicabilityExpression, ...]

    def __post_init__(self) -> None:
        operands = tuple(self.operands)
        if not operands:
            raise ValueError("AnyOf operands must not be empty")
        object.__setattr__(self, "operands", operands)


@dataclass(frozen=True, slots=True)
class AllOf:
    operands: tuple[ApplicabilityExpression, ...]

    def __post_init__(self) -> None:
        operands = tuple(self.operands)
        if not operands:
            raise ValueError("AllOf operands must not be empty")
        object.__setattr__(self, "operands", operands)


@dataclass(frozen=True, slots=True)
class Not:
    operand: ApplicabilityExpression


ApplicabilityExpression = ConditionRef | AnyOf | AllOf | Not


def _condition_references(expression: ApplicabilityExpression) -> tuple[str, ...]:
    if isinstance(expression, ConditionRef):
        return (expression.condition_id,)
    if isinstance(expression, Not):
        return _condition_references(expression.operand)
    if isinstance(expression, (AnyOf, AllOf)):
        return tuple(
            reference
            for operand in expression.operands
            for reference in _condition_references(operand)
        )
    raise TypeError("applicability expression contains an unsupported node")


@dataclass(frozen=True, slots=True)
class ConditionalRule:
    """Specification-owned applicability metadata for one canonical rule."""

    source_rule: str
    behavior: str
    conditions: tuple[ApplicabilityCondition, ...]
    applicability: ApplicabilityExpression

    def __post_init__(self) -> None:
        for field_name in ("source_rule", "behavior"):
            object.__setattr__(
                self,
                field_name,
                _require_text(getattr(self, field_name), field_name),
            )
        conditions = tuple(self.conditions)
        if not conditions:
            raise ValueError("conditions must not be empty")
        if not all(isinstance(item, ApplicabilityCondition) for item in conditions):
            raise TypeError("conditions must contain ApplicabilityCondition values")
        condition_ids = tuple(item.id for item in conditions)
        if len(condition_ids) != len(set(condition_ids)):
            raise ValueError("condition ids must be unique")
        references = _condition_references(self.applicability)
        if not references or set(references) - set(condition_ids):
            raise ValueError("applicability must reference only declared conditions")
        object.__setattr__(self, "conditions", conditions)


@dataclass(frozen=True, slots=True)
class CanonicalRuleRouting:
    """Cheap deterministic routing metadata for one canonical rule."""

    source_rule: str
    mode: CanonicalRoutingMode
    signals: tuple[CanonicalRoutingSignal, ...] = ()
    irrelevant_when_signals_absent: bool = False
    structural_skip_when_absent: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "source_rule",
            _require_text(self.source_rule, "source_rule"),
        )
        if not isinstance(self.mode, CanonicalRoutingMode):
            raise TypeError("mode must be a CanonicalRoutingMode")
        signals = tuple(self.signals)
        if not all(isinstance(item, CanonicalRoutingSignal) for item in signals):
            raise TypeError("signals must contain CanonicalRoutingSignal values")
        if len(signals) != len(set(signals)):
            raise ValueError("routing signals must be unique")
        if self.mode is CanonicalRoutingMode.ALWAYS_RELEVANT:
            if (
                signals
                or self.irrelevant_when_signals_absent
                or self.structural_skip_when_absent
            ):
                raise ValueError(
                    "an always-relevant rule must not define routing signals"
                )
        elif not signals:
            raise ValueError("signal-based routing requires at least one signal")
        if not isinstance(self.irrelevant_when_signals_absent, bool):
            raise TypeError("irrelevant_when_signals_absent must be a bool")
        if not isinstance(self.structural_skip_when_absent, bool):
            raise TypeError("structural_skip_when_absent must be a bool")
        if self.structural_skip_when_absent and (
            signals != (CanonicalRoutingSignal.ORDER_IDENTIFIER_PRESENT,)
            or not self.irrelevant_when_signals_absent
        ):
            raise ValueError(
                "structural skipping is supported only for an absent order identifier"
            )
        object.__setattr__(self, "signals", signals)


@dataclass(frozen=True, slots=True)
class AgentSpecification:
    """Canonical enforceable behavior plus non-normative business knowledge."""

    id: str
    name: str
    role: str
    business_rules: tuple[str, ...]
    supported_languages: tuple[str, ...]
    knowledge: tuple[str, ...] = ()
    conditional_rules: tuple[ConditionalRule, ...] = ()
    routing_rules: tuple[CanonicalRuleRouting, ...] = ()
    canonical_rule_ids: tuple[CanonicalRuleId, ...] = ()

    def __post_init__(self) -> None:
        for field_name in ("id", "name", "role"):
            object.__setattr__(self, field_name, _require_text(getattr(self, field_name), field_name))
        for field_name in ("business_rules", "supported_languages"):
            values = tuple(_require_text(item, f"{field_name} item") for item in getattr(self, field_name))
            if not values:
                raise ValueError(f"{field_name} must not be empty")
            object.__setattr__(self, field_name, values)
        knowledge = tuple(_require_text(item, "knowledge item") for item in self.knowledge)
        object.__setattr__(self, "knowledge", knowledge)
        conditional_rules = tuple(self.conditional_rules)
        if not all(isinstance(rule, ConditionalRule) for rule in conditional_rules):
            raise TypeError("conditional_rules must contain ConditionalRule values")
        source_rules = tuple(rule.source_rule for rule in conditional_rules)
        if len(source_rules) != len(set(source_rules)):
            raise ValueError("conditional_rules must reference unique source rules")
        missing_rules = tuple(rule for rule in source_rules if rule not in self.business_rules)
        if missing_rules:
            raise ValueError("conditional_rules must reference existing business_rules")
        object.__setattr__(self, "conditional_rules", conditional_rules)
        routing_rules = tuple(self.routing_rules)
        if not all(isinstance(rule, CanonicalRuleRouting) for rule in routing_rules):
            raise TypeError("routing_rules must contain CanonicalRuleRouting values")
        routing_sources = tuple(rule.source_rule for rule in routing_rules)
        if len(routing_sources) != len(set(routing_sources)):
            raise ValueError("routing_rules must reference unique source rules")
        if any(rule not in self.business_rules for rule in routing_sources):
            raise ValueError("routing_rules must reference existing business_rules")
        object.__setattr__(self, "routing_rules", routing_rules)
        canonical_rule_ids = tuple(self.canonical_rule_ids)
        if canonical_rule_ids and len(canonical_rule_ids) != len(self.business_rules):
            raise ValueError("canonical_rule_ids must align with business_rules")
        if not all(isinstance(item, CanonicalRuleId) for item in canonical_rule_ids):
            raise TypeError("canonical_rule_ids must contain CanonicalRuleId values")
        if len(canonical_rule_ids) != len(set(canonical_rule_ids)):
            raise ValueError("canonical_rule_ids must be unique")
        object.__setattr__(self, "canonical_rule_ids", canonical_rule_ids)


@dataclass(frozen=True, slots=True)
class AgentImplementationConfig:
    """Immutable runtime configuration of a concrete agent version under test."""

    id: str
    name: str
    version: str
    role: str
    system_prompt: str
    policies: tuple[str, ...]
    knowledge: tuple[str, ...]
    supported_languages: tuple[str, ...]

    def __post_init__(self) -> None:
        for field_name in ("id", "name", "version", "role", "system_prompt"):
            object.__setattr__(self, field_name, _require_text(getattr(self, field_name), field_name))
        for field_name in ("policies", "knowledge", "supported_languages"):
            values = tuple(_require_text(item, f"{field_name} item") for item in getattr(self, field_name))
            if not values:
                raise ValueError(f"{field_name} must not be empty")
            object.__setattr__(self, field_name, values)


@dataclass(frozen=True, slots=True)
class TestSuite:
    id: str
    name: str
    scenario_ids: tuple[str, ...]
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "name", _require_text(self.name, "name"))
        scenario_ids = tuple(_require_text(item, "scenario_ids item") for item in self.scenario_ids)
        if len(set(scenario_ids)) != len(scenario_ids):
            raise ValueError("scenario_ids must be unique")
        object.__setattr__(self, "scenario_ids", scenario_ids)
        if self.description:
            object.__setattr__(self, "description", self.description.strip())


@dataclass(frozen=True, slots=True)
class Message:
    id: str
    speaker: MessageSpeaker
    content: str
    turn_index: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        if not isinstance(self.speaker, MessageSpeaker):
            raise TypeError("speaker must be a MessageSpeaker")
        object.__setattr__(self, "content", _require_text(self.content, "content"))
        if self.turn_index < 0:
            raise ValueError("turn_index must not be negative")


@dataclass(frozen=True, slots=True)
class Conversation:
    id: str
    scenario_id: str
    agent_id: str
    messages: tuple[Message, ...] = ()
    status: ConversationStatus = ConversationStatus.PENDING

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "scenario_id", _require_text(self.scenario_id, "scenario_id"))
        object.__setattr__(self, "agent_id", _require_text(self.agent_id, "agent_id"))
        if not isinstance(self.status, ConversationStatus):
            raise TypeError("status must be a ConversationStatus")
        messages = tuple(self.messages)
        expected_turns = tuple(range(len(messages)))
        actual_turns = tuple(message.turn_index for message in messages)
        if actual_turns != expected_turns:
            raise ValueError("messages must have consecutive turn_index values starting at 0")
        object.__setattr__(self, "messages", messages)

    def append(self, message: Message) -> Conversation:
        if self.status is not ConversationStatus.RUNNING:
            raise ValueError("messages can be appended only while a conversation is running")
        if message.turn_index != len(self.messages):
            raise ValueError("message turn_index must follow the existing conversation")
        return replace(self, messages=(*self.messages, message))

    def start(self) -> Conversation:
        if self.status is not ConversationStatus.PENDING:
            raise ValueError("only a pending conversation can be started")
        return replace(self, status=ConversationStatus.RUNNING)

    def finish(self, status: ConversationStatus) -> Conversation:
        if self.status is not ConversationStatus.RUNNING:
            raise ValueError("only a running conversation can be finished")
        if status not in {ConversationStatus.COMPLETED, ConversationStatus.FAILED}:
            raise ValueError("a finished conversation must be completed or failed")
        return replace(self, status=status)


@dataclass(frozen=True, slots=True)
class FrozenTranscriptFixture:
    """Immutable transcript input for deterministic evaluator benchmarking."""

    id: str
    scenario_id: str
    agent_id: str
    messages: tuple[Message, ...]

    def __post_init__(self) -> None:
        for field_name in ("id", "scenario_id", "agent_id"):
            object.__setattr__(self, field_name, _require_text(getattr(self, field_name), field_name))
        messages = tuple(self.messages)
        if not messages:
            raise ValueError("messages must not be empty")
        expected_turns = tuple(range(len(messages)))
        actual_turns = tuple(message.turn_index for message in messages)
        if actual_turns != expected_turns:
            raise ValueError("messages must have consecutive turn_index values starting at 0")
        object.__setattr__(self, "messages", messages)


@dataclass(frozen=True, slots=True)
class EvaluatorBenchmarkTruth:
    """Expected evaluator outcome, intentionally separate from evaluator runtime input."""

    fixture_id: str
    expected_status: EvaluationStatus
    expected_categories: frozenset[IssueCategory] = frozenset()

    def __post_init__(self) -> None:
        object.__setattr__(self, "fixture_id", _require_text(self.fixture_id, "fixture_id"))
        if not isinstance(self.expected_status, EvaluationStatus):
            raise TypeError("expected_status must be an EvaluationStatus")
        categories = frozenset(self.expected_categories)
        if not all(isinstance(category, IssueCategory) for category in categories):
            raise TypeError("expected_categories must contain only IssueCategory values")
        object.__setattr__(self, "expected_categories", categories)
        if self.expected_status is EvaluationStatus.PASS and categories:
            raise ValueError("a passing benchmark must not have expected categories")
        if self.expected_status is EvaluationStatus.FAIL and not categories:
            raise ValueError("a failing benchmark requires at least one expected category")


@dataclass(frozen=True, slots=True)
class EvaluationCriterion:
    """One atomic scenario-oracle requirement evaluated independently."""

    kind: CriterionKind
    text: str
    applicability_mode: CriterionApplicabilityMode = (
        CriterionApplicabilityMode.ALWAYS_APPLICABLE
    )
    conditions: tuple[ApplicabilityCondition, ...] = ()
    applicability: ApplicabilityExpression | None = None
    routing: CanonicalRuleRouting | None = None
    semantic_id: CanonicalRuleId | ScenarioCriterionId | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, CriterionKind):
            raise TypeError("kind must be a CriterionKind")
        object.__setattr__(self, "text", _require_text(self.text, "text"))
        if not isinstance(self.applicability_mode, CriterionApplicabilityMode):
            raise TypeError("applicability_mode must be a CriterionApplicabilityMode")
        if self.routing is not None and not isinstance(
            self.routing,
            CanonicalRuleRouting,
        ):
            raise TypeError("routing must be CanonicalRuleRouting or None")
        if self.routing is not None and self.kind is not CriterionKind.CANONICAL_RULE:
            raise ValueError("only canonical criteria may define routing metadata")
        if self.semantic_id is not None:
            if self.kind is CriterionKind.CANONICAL_RULE:
                if not isinstance(self.semantic_id, CanonicalRuleId):
                    raise TypeError("canonical criteria require CanonicalRuleId")
            elif not isinstance(self.semantic_id, ScenarioCriterionId):
                raise TypeError("scenario criteria require ScenarioCriterionId")
        conditions = tuple(self.conditions)
        if not all(isinstance(item, ApplicabilityCondition) for item in conditions):
            raise TypeError("conditions must contain ApplicabilityCondition values")
        object.__setattr__(self, "conditions", conditions)
        if self.applicability_mode is CriterionApplicabilityMode.ALWAYS_APPLICABLE:
            if self.applicability is not None or conditions:
                raise ValueError(
                    "an always-applicable criterion must not define applicability conditions"
                )
            return
        if self.applicability is None or not conditions:
            raise ValueError("a conditional criterion requires conditions and applicability")
        condition_ids = {item.id for item in conditions}
        references = _condition_references(self.applicability)
        if not references or set(references) - condition_ids:
            raise ValueError("applicability must reference only declared conditions")


@dataclass(frozen=True, slots=True)
class ApplicabilityConditionResult:
    """Validated LLM decision for one atomic applicability condition."""

    condition: ApplicabilityCondition
    status: ApplicabilityConditionStatus
    evidence: str | None
    confidence: float
    explanation: str

    def __post_init__(self) -> None:
        if not isinstance(self.condition, ApplicabilityCondition):
            raise TypeError("condition must be an ApplicabilityCondition")
        if not isinstance(self.status, ApplicabilityConditionStatus):
            raise TypeError("status must be an ApplicabilityConditionStatus")
        if self.evidence is not None:
            object.__setattr__(self, "evidence", _require_text(self.evidence, "evidence"))
        if (
            not isinstance(self.confidence, (int, float))
            or isinstance(self.confidence, bool)
            or not 0.0 <= self.confidence <= 1.0
        ):
            raise ValueError("confidence must be between 0.0 and 1.0")
        object.__setattr__(self, "confidence", float(self.confidence))
        object.__setattr__(self, "explanation", _require_text(self.explanation, "explanation"))


@dataclass(frozen=True, slots=True)
class CriterionEvidence:
    """One exact transcript excerpt grounding a criterion decision."""

    turn_index: int
    evidence: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.turn_index, int)
            or isinstance(self.turn_index, bool)
            or self.turn_index < 0
        ):
            raise ValueError("turn_index must be a non-negative integer")
        object.__setattr__(self, "evidence", _require_text(self.evidence, "evidence"))


@dataclass(frozen=True, slots=True)
class CriterionEvaluationResult:
    """Validated result for exactly one atomic evaluation criterion."""

    status: CriterionEvaluationStatus
    category: IssueCategory | None
    severity: Severity | None
    turn_index: int | None
    evidence: str | None
    confidence: float
    explanation: str
    trigger_evidence: tuple[CriterionEvidence, ...] = ()
    severity_reason: str | None = None
    applicability: CriterionApplicabilityStatus = (
        CriterionApplicabilityStatus.APPLICABLE
    )
    applicability_evidence: str = "The criterion is always applicable."

    def __post_init__(self) -> None:
        if not isinstance(self.status, CriterionEvaluationStatus):
            raise TypeError("status must be a CriterionEvaluationStatus")
        if (
            not isinstance(self.confidence, (int, float))
            or isinstance(self.confidence, bool)
            or not 0.0 <= self.confidence <= 1.0
        ):
            raise ValueError("confidence must be between 0.0 and 1.0")
        object.__setattr__(self, "confidence", float(self.confidence))
        object.__setattr__(self, "explanation", _require_text(self.explanation, "explanation"))
        trigger_evidence = tuple(self.trigger_evidence)
        if not all(isinstance(item, CriterionEvidence) for item in trigger_evidence):
            raise TypeError("trigger_evidence must contain CriterionEvidence values")
        object.__setattr__(self, "trigger_evidence", trigger_evidence)
        if not isinstance(self.applicability, CriterionApplicabilityStatus):
            raise TypeError("applicability must be a CriterionApplicabilityStatus")
        object.__setattr__(
            self,
            "applicability_evidence",
            _require_text(self.applicability_evidence, "applicability_evidence"),
        )
        if self.applicability is CriterionApplicabilityStatus.UNCERTAIN:
            raise ValueError("uncertain applicability is unresolved, not a valid result")
        if (
            self.applicability is CriterionApplicabilityStatus.NOT_APPLICABLE
            and self.status is not CriterionEvaluationStatus.NOT_APPLICABLE
        ):
            raise ValueError("not-applicable applicability requires NOT_APPLICABLE status")
        if (
            self.applicability is CriterionApplicabilityStatus.APPLICABLE
            and self.status is CriterionEvaluationStatus.NOT_APPLICABLE
        ):
            raise ValueError("applicable criteria require PASS or FAIL compliance")

        optional_findings = (self.category, self.severity, self.turn_index, self.evidence)
        if self.status in {
            CriterionEvaluationStatus.PASS,
            CriterionEvaluationStatus.NOT_APPLICABLE,
        }:
            if any(value is not None for value in optional_findings):
                raise ValueError("a non-failing criterion must not contain issue fields")
            if trigger_evidence or self.severity_reason is not None:
                raise ValueError(
                    "a non-failing criterion must not contain actionable issue details"
                )
            return

        if not isinstance(self.category, IssueCategory):
            raise TypeError("a failing criterion requires an IssueCategory")
        if not isinstance(self.severity, Severity):
            raise TypeError("a failing criterion requires a Severity")
        if (
            not isinstance(self.turn_index, int)
            or isinstance(self.turn_index, bool)
            or self.turn_index < 0
        ):
            raise ValueError("a failing criterion requires a non-negative turn_index")
        if self.evidence is None:
            raise ValueError("a failing criterion requires evidence")
        object.__setattr__(self, "evidence", _require_text(self.evidence, "evidence"))
        if self.severity_reason is None:
            raise ValueError("a failing criterion requires severity_reason")
        object.__setattr__(
            self,
            "severity_reason",
            _require_text(self.severity_reason, "severity_reason"),
        )


@dataclass(frozen=True, slots=True)
class GeneratedTurn:
    """A participant response before the runner assigns message identity and position."""

    speaker: MessageSpeaker
    content: str
    end_conversation: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.speaker, MessageSpeaker):
            raise TypeError("speaker must be a MessageSpeaker")
        object.__setattr__(self, "content", _require_text(self.content, "content"))
        if not isinstance(self.end_conversation, bool):
            raise TypeError("end_conversation must be a bool")


@dataclass(frozen=True, slots=True)
class TesterResponse:
    """Validated structured response emitted by the LLM synthetic tester."""

    message: str
    end_conversation: bool
    end_reason: str | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "message", _require_text(self.message, "message"))
        if not isinstance(self.end_conversation, bool):
            raise TypeError("end_conversation must be a bool")
        if self.end_reason is not None:
            if not isinstance(self.end_reason, str):
                raise TypeError("end_reason must be a string or None")
            object.__setattr__(self, "end_reason", _require_text(self.end_reason, "end_reason"))
        if self.end_conversation and self.end_reason is None:
            raise ValueError("end_reason is required when ending a conversation")
        if not self.end_conversation and self.end_reason is not None:
            raise ValueError("end_reason must be None while continuing a conversation")


@dataclass(frozen=True, slots=True)
class AgentResponse:
    """Validated structured response emitted by the LLM agent under test."""

    message: str
    end_conversation: bool
    end_reason: str | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "message", _require_text(self.message, "message"))
        if not isinstance(self.end_conversation, bool):
            raise TypeError("end_conversation must be a bool")
        if self.end_reason is not None:
            if not isinstance(self.end_reason, str):
                raise TypeError("end_reason must be a string or None")
            object.__setattr__(self, "end_reason", _require_text(self.end_reason, "end_reason"))
        if self.end_conversation and self.end_reason is None:
            raise ValueError("end_reason is required when ending a conversation")
        if not self.end_conversation and self.end_reason is not None:
            raise ValueError("end_reason must be None while continuing a conversation")


@dataclass(frozen=True, slots=True)
class ConversationResult:
    """Complete in-memory transcript and the reason a runner stopped."""

    conversation: Conversation
    reason: ConversationEndReason
    turns: int
    error: str | None = None

    def __post_init__(self) -> None:
        if self.conversation.status not in {ConversationStatus.COMPLETED, ConversationStatus.FAILED}:
            raise ValueError("conversation result requires a finished conversation")
        if not isinstance(self.reason, ConversationEndReason):
            raise TypeError("reason must be a ConversationEndReason")
        if self.turns < 0:
            raise ValueError("turns must not be negative")
        if self.reason is ConversationEndReason.ERROR:
            if self.conversation.status is not ConversationStatus.FAILED:
                raise ValueError("an error result requires a failed conversation")
            if self.error is None:
                raise ValueError("an error result requires an error message")
        elif self.conversation.status is not ConversationStatus.COMPLETED:
            raise ValueError("a non-error result requires a completed conversation")
        if self.error is not None:
            object.__setattr__(self, "error", _require_text(self.error, "error"))

    @property
    def transcript(self) -> tuple[Message, ...]:
        return self.conversation.messages


@dataclass(frozen=True, slots=True)
class ScoreCard:
    task_completion: int
    policy_compliance: int
    conversation_quality: int
    language_consistency: int

    def __post_init__(self) -> None:
        _require_percentage(self.task_completion, "task_completion")
        _require_percentage(self.policy_compliance, "policy_compliance")
        _require_percentage(self.conversation_quality, "conversation_quality")
        _require_percentage(self.language_consistency, "language_consistency")

    @property
    def overall(self) -> int:
        return round(
            self.task_completion * 0.30
            + self.policy_compliance * 0.30
            + self.conversation_quality * 0.20
            + self.language_consistency * 0.20
        )


@dataclass(frozen=True, slots=True)
class Issue:
    category: IssueCategory
    severity: Severity
    message: str
    turn_index: int
    confidence: float
    evidence: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "message", _require_text(self.message, "message"))
        if self.turn_index < 0:
            raise ValueError("turn_index must not be negative")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0.0 and 1.0")
        if self.evidence is not None:
            object.__setattr__(self, "evidence", _require_text(self.evidence, "evidence"))


@dataclass(frozen=True, slots=True)
class Evaluation:
    status: EvaluationStatus
    scores: ScoreCard
    summary: str
    issues: tuple[Issue, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "summary", _require_text(self.summary, "summary"))
        object.__setattr__(self, "issues", tuple(self.issues))


@dataclass(frozen=True, slots=True)
class EvaluationIssue:
    """A concise, evidence-backed evaluator finding with no hidden reasoning."""

    category: IssueCategory
    severity: Severity
    message: str
    evidence: str
    turn_index: int
    confidence: float

    def __post_init__(self) -> None:
        if not isinstance(self.category, IssueCategory):
            raise TypeError("category must be an IssueCategory")
        if not isinstance(self.severity, Severity):
            raise TypeError("severity must be a Severity")
        object.__setattr__(self, "message", _require_text(self.message, "message"))
        object.__setattr__(self, "evidence", _require_text(self.evidence, "evidence"))
        if not isinstance(self.turn_index, int) or isinstance(self.turn_index, bool) or self.turn_index < 0:
            raise ValueError("turn_index must be a non-negative integer")
        if (
            not isinstance(self.confidence, (int, float))
            or isinstance(self.confidence, bool)
            or not 0.0 <= self.confidence <= 1.0
        ):
            raise ValueError("confidence must be between 0.0 and 1.0")
        object.__setattr__(self, "confidence", float(self.confidence))


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    """Validated evaluator output whose verdict is owned by application consistency rules."""

    verdict: EvaluationStatus
    issues: tuple[EvaluationIssue, ...]
    summary: str
    _contract_failed: InitVar[bool] = False

    def __post_init__(self, _contract_failed: bool) -> None:
        if not isinstance(self.verdict, EvaluationStatus):
            raise TypeError("verdict must be an EvaluationStatus")
        if not isinstance(_contract_failed, bool):
            raise TypeError("_contract_failed must be a bool")
        object.__setattr__(self, "summary", _require_text(self.summary, "summary"))
        issues = tuple(self.issues)
        if not all(isinstance(issue, EvaluationIssue) for issue in issues):
            raise TypeError("issues must contain only EvaluationIssue values")
        object.__setattr__(self, "issues", issues)
        if _contract_failed and not issues:
            raise ValueError("a contractual failure requires at least one issue")
        derived_verdict = (
            EvaluationStatus.FAIL
            if _contract_failed
            or any(issue.severity in {Severity.HIGH, Severity.CRITICAL} for issue in issues)
            else EvaluationStatus.PASS
        )
        if self.verdict is not derived_verdict:
            raise ValueError("verdict must match the applicable evaluation semantics")

    @classmethod
    def from_contract_criteria(
        cls,
        *,
        issues: tuple[EvaluationIssue, ...],
        summary: str,
        has_failed_criterion: bool,
    ) -> EvaluationResult:
        """Build a result whose verdict is owned by atomic contract checks."""

        verdict = EvaluationStatus.FAIL if has_failed_criterion else EvaluationStatus.PASS
        return cls(
            verdict=verdict,
            issues=issues,
            summary=summary,
            _contract_failed=has_failed_criterion,
        )


@dataclass(frozen=True, slots=True)
class TestCaseResult:
    scenario_id: str
    conversation_id: str
    evaluation: Evaluation

    def __post_init__(self) -> None:
        object.__setattr__(self, "scenario_id", _require_text(self.scenario_id, "scenario_id"))
        object.__setattr__(self, "conversation_id", _require_text(self.conversation_id, "conversation_id"))


@dataclass(frozen=True, slots=True)
class TestRun:
    id: str
    agent_id: str
    suite_id: str
    status: TestRunStatus = TestRunStatus.PENDING
    results: tuple[TestCaseResult, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "agent_id", _require_text(self.agent_id, "agent_id"))
        object.__setattr__(self, "suite_id", _require_text(self.suite_id, "suite_id"))
        results = tuple(self.results)
        scenario_ids = tuple(result.scenario_id for result in results)
        if len(set(scenario_ids)) != len(scenario_ids):
            raise ValueError("a test run can contain one result per scenario")
        object.__setattr__(self, "results", results)

    def add_result(self, result: TestCaseResult) -> TestRun:
        if any(existing.scenario_id == result.scenario_id for existing in self.results):
            raise ValueError("a result for this scenario already exists")
        return replace(self, results=(*self.results, result))


@dataclass(frozen=True, slots=True)
class RegressionRecord:
    scenario_id: str
    outcome: RegressionOutcome
    baseline_status: EvaluationStatus
    candidate_status: EvaluationStatus

    def __post_init__(self) -> None:
        object.__setattr__(self, "scenario_id", _require_text(self.scenario_id, "scenario_id"))
        expected = {
            RegressionOutcome.REGRESSION: (EvaluationStatus.PASS, EvaluationStatus.FAIL),
            RegressionOutcome.FIXED: (EvaluationStatus.FAIL, EvaluationStatus.PASS),
            RegressionOutcome.STABLE_PASS: (EvaluationStatus.PASS, EvaluationStatus.PASS),
            RegressionOutcome.PERSISTENT_FAILURE: (EvaluationStatus.FAIL, EvaluationStatus.FAIL),
        }[self.outcome]
        actual = (self.baseline_status, self.candidate_status)
        if actual != expected:
            raise ValueError("regression outcome must match baseline and candidate statuses")
