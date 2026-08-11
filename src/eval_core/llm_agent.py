"""LLM-backed adapter for the test agent, isolated from tester and evaluation context."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from eval_core.domain import AgentImplementationConfig, AgentResponse, Conversation, GeneratedTurn, MessageSpeaker
from eval_core.interfaces import LLMProvider
from eval_core.llm_tester import LLMResponseError
from eval_core.prompts import build_llm_agent_prompt


AGENT_RESPONSE_SCHEMA: dict[str, object] = {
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
class LLMAgentAdapter:
    provider: LLMProvider

    def respond(self, *, agent: AgentImplementationConfig, conversation: Conversation) -> GeneratedTurn:
        prompt = build_llm_agent_prompt(config=agent, conversation=conversation)
        raw_response = self.provider.generate_structured(prompt=prompt, schema=AGENT_RESPONSE_SCHEMA)
        response = parse_agent_response(raw_response)
        return GeneratedTurn(
            speaker=MessageSpeaker.AGENT,
            content=response.message,
            end_conversation=response.end_conversation,
        )


def parse_agent_response(raw_response: str) -> AgentResponse:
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
        return AgentResponse(
            message=payload["message"],
            end_conversation=payload["end_conversation"],
            end_reason=payload["end_reason"],
        )
    except (TypeError, ValueError) as error:
        raise LLMResponseError(f"LLM response is invalid: {error}") from error
