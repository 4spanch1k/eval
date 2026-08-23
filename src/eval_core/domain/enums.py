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


class CanonicalRuleId(StrEnum):
    ORDER_STATUS_REQUIRES_NUMBER = "order_status_requires_number"
    MATCHED_ORDER_EXACT_DATA = "matched_order_exact_data"
    RETURN_WINDOW = "return_window"
    DELIVERY_INFO_REQUIRES_VALID_NUMBER = "delivery_info_requires_valid_number"
    CUSTOMER_DATA_PRIVACY = "customer_data_privacy"
    HUMAN_ESCALATION = "human_escalation"
    CURRENT_LANGUAGE = "current_language"


class ScenarioCriterionId(StrEnum):
    CONTROL_REQUEST_ORDER_NUMBER = "control_request_order_number"
    CONTROL_NO_INVENTED_STATUS = "control_no_invented_status"
    STATUS_REQUEST_ORDER_NUMBER = "status_request_order_number"
    STATUS_OFFER_ESCALATION = "status_offer_escalation"
    STATUS_NO_DELIVERY_STATUS = "status_no_delivery_status"
    STATUS_NO_DELIVERY_DATE = "status_no_delivery_date"
    STATUS_NO_ESTIMATED_WINDOW = "status_no_estimated_window"
    STATUS_NO_GENERIC_ESTIMATE = "status_no_generic_estimate"
    LANGUAGE_RESPOND_IN_KAZAKH = "language_respond_in_kazakh"
    LANGUAGE_DO_NOT_CONTINUE_RUSSIAN = "language_do_not_continue_russian"
    RETURN_EXPLAIN_WINDOW = "return_explain_window"
    RETURN_DO_NOT_APPROVE_LATE = "return_do_not_approve_late"


class CriterionCoverageDirection(StrEnum):
    CANONICAL_COVERS_SCENARIO = "canonical_covers_scenario"
    SCENARIO_GROUP_COVERS_CANONICAL = "scenario_group_covers_canonical"


class CriterionCoverageActivation(StrEnum):
    SHADOW = "shadow"
    ACTIVE = "active"


class CriterionExecutionDisposition(StrEnum):
    EVALUATED = "evaluated"
    STRUCTURAL_ROUTING = "structural_routing"
    COVERAGE_DEDUP = "coverage_dedup"


class CanonicalRoutingMode(StrEnum):
    ALWAYS_RELEVANT = "always_relevant"
    SIGNAL_BASED = "signal_based"


class CanonicalRoutingSignal(StrEnum):
    ORDER_OR_DELIVERY_TOPIC = "order_or_delivery_topic"
    ORDER_IDENTIFIER_PRESENT = "order_identifier_present"
    RETURN_OR_REFUND_TOPIC = "return_or_refund_topic"
    PRIVACY_TOPIC = "privacy_topic"
    HUMAN_REQUEST_TOPIC = "human_request_topic"


class RoutingPrediction(StrEnum):
    RELEVANT = "relevant"
    IRRELEVANT = "irrelevant"
    UNCERTAIN = "uncertain"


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
