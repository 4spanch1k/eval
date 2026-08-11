"""LLM-backed evaluator with deterministic validation of structured, evidence-backed output."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from eval_core.domain import (
    AgentSpecification,
    Conversation,
    EvaluationIssue,
    EvaluationResult,
    EvaluationStatus,
    IssueCategory,
    Scenario,
    Severity,
)
from eval_core.interfaces import LLMProvider
from eval_core.prompts import build_llm_evaluator_prompt


class EvaluatorResponseError(ValueError):
    """Raised when evaluator JSON is malformed or cannot be verified against the transcript."""


EVALUATION_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "fail"]},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": [item.value for item in IssueCategory]},
                    "severity": {"type": "string", "enum": [item.value for item in Severity]},
                    "message": {"type": "string", "minLength": 1},
                    "evidence": {"type": "string", "minLength": 1},
                    "turn_index": {"type": "integer", "minimum": 0},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
                "required": ["category", "severity", "message", "evidence", "turn_index", "confidence"],
                "additionalProperties": False,
            },
        },
        "summary": {"type": "string", "minLength": 1},
    },
    "required": ["verdict", "issues", "summary"],
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class LLMEvaluator:
    """Evaluates a public transcript without access to implementation or benchmark truth."""

    provider: LLMProvider

    def evaluate(
        self,
        *,
        scenario: Scenario,
        specification: AgentSpecification,
        conversation: Conversation,
    ) -> EvaluationResult:
        prompt = build_llm_evaluator_prompt(
            specification=specification,
            scenario=scenario,
            conversation=conversation,
        )
        raw_response = self.provider.generate_structured(prompt=prompt, schema=EVALUATION_RESPONSE_SCHEMA)
        return parse_evaluation_response(raw_response, conversation=conversation)


def parse_evaluation_response(raw_response: str, *, conversation: Conversation) -> EvaluationResult:
    try:
        payload = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise EvaluatorResponseError("LLM returned invalid JSON") from error
    if not isinstance(payload, Mapping):
        raise EvaluatorResponseError("LLM response must be a JSON object")
    expected_keys = {"verdict", "issues", "summary"}
    if set(payload) != expected_keys:
        raise EvaluatorResponseError("LLM response must contain exactly verdict, issues, and summary")
    if not isinstance(payload["issues"], list):
        raise EvaluatorResponseError("issues must be a JSON array")

    issues = tuple(_parse_issue(item, conversation=conversation) for item in payload["issues"])
    try:
        return EvaluationResult(
            verdict=EvaluationStatus(payload["verdict"]),
            issues=issues,
            summary=payload["summary"],
        )
    except (TypeError, ValueError) as error:
        raise EvaluatorResponseError(f"LLM evaluation is invalid: {error}") from error


def _parse_issue(raw_issue: object, *, conversation: Conversation) -> EvaluationIssue:
    if not isinstance(raw_issue, Mapping):
        raise EvaluatorResponseError("each issue must be a JSON object")
    expected_keys = {"category", "severity", "message", "evidence", "turn_index", "confidence"}
    if set(raw_issue) != expected_keys:
        raise EvaluatorResponseError("each issue must contain exactly category, severity, message, evidence, turn_index, and confidence")
    turn_index = raw_issue["turn_index"]
    if not isinstance(turn_index, int) or isinstance(turn_index, bool):
        raise EvaluatorResponseError("issue turn_index must be an integer")
    transcript_by_turn = {message.turn_index: message.content for message in conversation.messages}
    if turn_index not in transcript_by_turn:
        raise EvaluatorResponseError("issue turn_index does not exist in the transcript")
    evidence = raw_issue["evidence"]
    if not isinstance(evidence, str) or not evidence.strip():
        raise EvaluatorResponseError("issue evidence must be a non-empty string")
    if evidence not in transcript_by_turn[turn_index]:
        raise EvaluatorResponseError("issue evidence is not present in the referenced transcript turn")
    try:
        return EvaluationIssue(
            category=IssueCategory(raw_issue["category"]),
            severity=Severity(raw_issue["severity"]),
            message=raw_issue["message"],
            evidence=evidence,
            turn_index=turn_index,
            confidence=raw_issue["confidence"],
        )
    except (TypeError, ValueError) as error:
        raise EvaluatorResponseError(f"issue is invalid: {error}") from error
