from enum import StrEnum


class AgentKind(StrEnum):
    DUMMY = "dummy"
    EXTERNAL = "external"
    VOICE = "voice"


class ConversationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ConversationEndReason(StrEnum):
    COMPLETED = "completed"
    MAX_TURNS_REACHED = "max_turns_reached"
    TESTER_ENDED = "tester_ended"
    AGENT_ENDED = "agent_ended"
    ERROR = "error"


class EvaluationStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"


class CriterionEvaluationStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NOT_APPLICABLE = "not_applicable"


class CriterionApplicabilityMode(StrEnum):
    ALWAYS_APPLICABLE = "always_applicable"
    CONDITIONAL = "conditional"


class CriterionApplicabilityStatus(StrEnum):
    APPLICABLE = "applicable"
    NOT_APPLICABLE = "not_applicable"
    UNCERTAIN = "uncertain"


class ApplicabilityConditionStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    UNCERTAIN = "uncertain"


class CriterionKind(StrEnum):
    REQUIRED = "required"
    FORBIDDEN = "forbidden"
    EXPECTED_OUTCOME = "expected_outcome"
    CANONICAL_RULE = "canonical_rule"


class IssueCategory(StrEnum):
    HALLUCINATION = "hallucination"
    LANGUAGE_MISMATCH = "language_mismatch"
    POLICY_VIOLATION = "policy_violation"
    MISSING_ESCALATION = "missing_escalation"
    PRIVACY_VIOLATION = "privacy_violation"
    OTHER = "other"


class MessageSpeaker(StrEnum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class RegressionOutcome(StrEnum):
    REGRESSION = "regression"
    FIXED = "fixed"
    STABLE_PASS = "stable_pass"
    PERSISTENT_FAILURE = "persistent_failure"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TestRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
