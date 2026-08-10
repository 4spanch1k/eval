from __future__ import annotations

from dataclasses import dataclass, replace

from eval_core.domain.enums import (
    AgentKind,
    ConversationStatus,
    EvaluationStatus,
    IssueCategory,
    MessageSpeaker,
    RegressionOutcome,
    Severity,
    TestRunStatus,
)


def _require_text(value: str, field_name: str) -> str:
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
class ScenarioExpectation:
    required_behaviors: tuple[str, ...] = ()
    forbidden_behaviors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        required = tuple(_require_text(item, "required_behaviors item") for item in self.required_behaviors)
        forbidden = tuple(_require_text(item, "forbidden_behaviors item") for item in self.forbidden_behaviors)
        object.__setattr__(self, "required_behaviors", required)
        object.__setattr__(self, "forbidden_behaviors", forbidden)


@dataclass(frozen=True, slots=True)
class Scenario:
    id: str
    name: str
    description: str
    persona: ScenarioPersona
    goal: str
    expectation: ScenarioExpectation
    behavior: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    max_turns: int = 8

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "id"))
        object.__setattr__(self, "name", _require_text(self.name, "name"))
        object.__setattr__(self, "description", _require_text(self.description, "description"))
        object.__setattr__(self, "goal", _require_text(self.goal, "goal"))
        if self.max_turns < 1:
            raise ValueError("max_turns must be at least 1")
        object.__setattr__(self, "behavior", tuple(_require_text(item, "behavior item") for item in self.behavior))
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
        messages = tuple(self.messages)
        expected_turns = tuple(range(len(messages)))
        actual_turns = tuple(message.turn_index for message in messages)
        if actual_turns != expected_turns:
            raise ValueError("messages must have consecutive turn_index values starting at 0")
        object.__setattr__(self, "messages", messages)

    def append(self, message: Message) -> Conversation:
        if message.turn_index != len(self.messages):
            raise ValueError("message turn_index must follow the existing conversation")
        return replace(self, messages=(*self.messages, message))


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
