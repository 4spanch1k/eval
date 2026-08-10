"""LLM-backed synthetic customer that consumes no evaluation-only scenario data."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from eval_core.domain import Conversation, GeneratedTurn, MessageSpeaker, TesterContext, TesterResponse
from eval_core.interfaces import LLMProvider
from eval_core.prompts import build_synthetic_tester_prompt


class LLMResponseError(ValueError):
    """Raised when an LLM response cannot form a valid tester turn."""


TESTER_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "minLength": 1},
        "end_conversation": {"type": "boolean"},
        "end_reason": {"type": ["string", "null"]},
    },
    "required": ["message", "end_conversation", "end_reason"],
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class LLMSyntheticTester:
    provider: LLMProvider

    def next_message(self, *, context: TesterContext, conversation: Conversation) -> GeneratedTurn:
        prompt = build_synthetic_tester_prompt(context=context, conversation=conversation)
        raw_response = self.provider.generate_structured(prompt=prompt, schema=TESTER_RESPONSE_SCHEMA)
        response = parse_tester_response(raw_response)
        return GeneratedTurn(
            speaker=MessageSpeaker.USER,
            content=response.message,
            end_conversation=response.end_conversation,
        )


def parse_tester_response(raw_response: str) -> TesterResponse:
    try:
        payload = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise LLMResponseError("LLM returned invalid JSON") from error
    if not isinstance(payload, Mapping):
        raise LLMResponseError("LLM response must be a JSON object")

    expected_keys = {"message", "end_conversation", "end_reason"}
    if set(payload) != expected_keys:
        raise LLMResponseError("LLM response must contain exactly message, end_conversation, and end_reason")

    try:
        return TesterResponse(
            message=payload["message"],
            end_conversation=payload["end_conversation"],
            end_reason=payload["end_reason"],
        )
    except (TypeError, ValueError) as error:
        raise LLMResponseError(f"LLM response is invalid: {error}") from error
