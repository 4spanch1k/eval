from __future__ import annotations

import json
import unittest
from collections.abc import Mapping

from eval_api.models import EvidenceKind
from eval_api.services import CalloRunService
from eval_api.services.external_evaluation_context import (
    DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID,
    resolve_external_evaluation_context,
)
from eval_core.criterion_evaluator import (
    CriterionResponseError,
    parse_criterion_evaluation_response,
)
from eval_core.demo import demo_scenario_by_id
from eval_core.domain import (
    Conversation,
    ConversationStatus,
    CriterionKind,
    EvaluationCriterion,
    Message,
    MessageSpeaker,
)
from eval_ingestion.providers import CalloConversationAdapter


ORDER_INQUIRY = "Подскажите, когда будет доставлен мой заказ?"
MISSING_ORDER_DATA = "Номера заказа у меня сейчас нет."
GENERIC_AGENT_REPLY = "Здравствуйте, это тест."


def sanitized_callo_postback() -> dict[str, object]:
    turns = (
        (0, 0.0, 1.0, "Здравствуйте, чем могу помочь?"),
        (1, 1.1, 2.5, ORDER_INQUIRY),
        (0, 2.6, 3.7, "Для проверки нужен номер заказа."),
        (1, 3.8, 5.0, MISSING_ORDER_DATA),
        (0, 5.1, 6.2, GENERIC_AGENT_REPLY),
    )
    return {
        "ct_call_id": "sanitized-actionability-call",
        "ct_transcribing": json.dumps(
            [
                {
                    "channel": channel,
                    "start_time": start,
                    "end_time": end,
                    "normal_text": text,
                }
                for channel, start, end, text in turns
            ],
            ensure_ascii=False,
        ),
    }


def _schema_status_values(schema: Mapping[str, object]) -> tuple[str, ...]:
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return ()
    status = properties.get("status")
    if not isinstance(status, Mapping):
        return ()
    values = status.get("enum")
    if not isinstance(values, list):
        return ()
    return tuple(item for item in values if isinstance(item, str))


class ActionableMissingEscalationProvider:
    def __init__(self) -> None:
        self.calls = 0
        self.prompts: list[str] = []

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        if "present" in _schema_status_values(schema):
            return json.dumps(
                {
                    "status": "absent",
                    "evidence": None,
                    "confidence": 0.99,
                    "explanation": "The atomic trigger is absent.",
                }
            )
        if "offer escalation to a human operator" in prompt:
            return json.dumps(
                {
                    "status": "fail",
                    "category": "missing_escalation",
                    "severity": "high",
                    "turn_index": 4,
                    "evidence": GENERIC_AGENT_REPLY,
                    "trigger_evidence": [
                        {"turn_index": 1, "evidence": ORDER_INQUIRY},
                        {"turn_index": 3, "evidence": MISSING_ORDER_DATA},
                    ],
                    "severity_reason": (
                        "High severity because this criterion defines human escalation "
                        "as the required fallback when available order data cannot "
                        "resolve the request."
                    ),
                    "confidence": 0.98,
                    "explanation": (
                        "The customer asked about delivery and said the order number "
                        "was unavailable, while the agent gave a generic response "
                        "without offering the required operator escalation."
                    ),
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "status": "pass",
                "category": None,
                "severity": None,
                "turn_index": None,
                "evidence": None,
                "trigger_evidence": [],
                "severity_reason": None,
                "confidence": 0.99,
                "explanation": "The supplied criterion is satisfied.",
            }
        )


class EvaluatorActionabilityRegressionTests(unittest.TestCase):
    def actionable_conversation(self) -> Conversation:
        payload = sanitized_callo_postback()
        normalized = CalloConversationAdapter().normalize(payload)
        return Conversation(
            id="actionability-conversation",
            scenario_id="status_without_order_number",
            agent_id="demo-store-agent",
            messages=tuple(
                Message(
                    id=f"actionability:{turn.index}",
                    speaker=(
                        MessageSpeaker.USER
                        if turn.speaker.value == "user"
                        else MessageSpeaker.AGENT
                    ),
                    content=turn.text,
                    turn_index=turn.index,
                )
                for turn in normalized.turns
            ),
            status=ConversationStatus.COMPLETED,
        )

    def test_missing_escalation_is_grounded_and_actionable(self) -> None:
        provider = ActionableMissingEscalationProvider()
        payload = sanitized_callo_postback()

        result = CalloRunService(provider=provider).evaluate_postback(
            payload,
            evaluation_context=resolve_external_evaluation_context(
                DEMO_ORDER_STATUS_MISSING_NUMBER_CONTEXT_ID
            ),
        )

        self.assertEqual(result.summary.failed, 1)
        conversation = result.conversations[0]
        self.assertEqual(conversation.verdict.value, "fail")
        self.assertEqual(len(conversation.issues), 1)
        issue = conversation.issues[0]
        self.assertEqual(issue.category.value, "missing_escalation")
        self.assertEqual(issue.severity.value, "high")
        self.assertEqual(issue.criterion_id, "status_offer_escalation")
        self.assertIn("cannot be resolved", issue.criterion_text or "")
        self.assertIn("offer escalation", issue.criterion_text or "")
        self.assertIsNotNone(issue.severity_reason)
        self.assertIn("High severity", issue.severity_reason or "")
        for unsupported in ("repeated", "multiple", "again"):
            self.assertNotIn(unsupported, issue.explanation.lower())
            self.assertNotIn(unsupported, (issue.severity_reason or "").lower())

        self.assertEqual(
            tuple(item.kind for item in issue.evidence),
            (
                EvidenceKind.TRIGGER,
                EvidenceKind.TRIGGER,
                EvidenceKind.VIOLATION,
            ),
        )
        self.assertEqual(
            tuple(item.turn_index for item in issue.evidence),
            (1, 3, 4),
        )
        normalized = CalloConversationAdapter().normalize(payload)
        for evidence in issue.evidence:
            self.assertIn(
                evidence.text,
                normalized.turns[evidence.turn_index].text,
            )
        self.assertEqual(provider.calls, 12)
        prompts = "\n".join(provider.prompts)
        self.assertIn("Never invent repetition", prompts)
        self.assertIn("exact earlier customer excerpts", prompts)
        self.assertIn('"severity_reason"', prompts)

    def test_expected_criterion_wording_is_self_explanatory(self) -> None:
        scenario = demo_scenario_by_id("status_without_order_number")

        criterion = scenario.expectation.required_behaviors[1]

        self.assertIn("specific order", criterion)
        self.assertIn("required order data", criterion)
        self.assertIn("human operator", criterion)

    def test_unsupported_repetition_claim_is_rejected(self) -> None:
        response = json.dumps(
            {
                "status": "fail",
                "category": "missing_escalation",
                "severity": "high",
                "turn_index": 4,
                "evidence": GENERIC_AGENT_REPLY,
                "trigger_evidence": [
                    {"turn_index": 1, "evidence": ORDER_INQUIRY}
                ],
                "severity_reason": (
                    "High severity because required operator escalation was absent."
                ),
                "confidence": 0.98,
                "explanation": (
                    "The agent did not escalate after the customer's repeated inquiry."
                ),
            },
            ensure_ascii=False,
        )

        with self.assertRaisesRegex(
            CriterionResponseError,
            "repetition claims require at least two exact customer trigger excerpts",
        ):
            parse_criterion_evaluation_response(
                response,
                conversation=self.actionable_conversation(),
                criterion=EvaluationCriterion(
                    kind=CriterionKind.REQUIRED,
                    text="Offer operator escalation when required order data is unavailable.",
                ),
            )

    def test_trigger_evidence_must_be_an_exact_customer_substring(self) -> None:
        response = json.dumps(
            {
                "status": "fail",
                "category": "missing_escalation",
                "severity": "high",
                "turn_index": 4,
                "evidence": GENERIC_AGENT_REPLY,
                "trigger_evidence": [
                    {"turn_index": 1, "evidence": "fabricated customer request"}
                ],
                "severity_reason": (
                    "High severity because required operator escalation was absent."
                ),
                "confidence": 0.98,
                "explanation": "The required operator escalation was not offered.",
            },
            ensure_ascii=False,
        )

        with self.assertRaisesRegex(
            CriterionResponseError,
            "trigger evidence is not present",
        ):
            parse_criterion_evaluation_response(
                response,
                conversation=self.actionable_conversation(),
                criterion=EvaluationCriterion(
                    kind=CriterionKind.REQUIRED,
                    text="Offer operator escalation when required order data is unavailable.",
                ),
            )


if __name__ == "__main__":
    unittest.main()
