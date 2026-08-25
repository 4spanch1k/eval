"""Normalize an already-loaded completed Vapi call without network access."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from eval_ingestion.errors import (
    EmptyTranscriptError,
    IncompleteExternalConversationError,
    InvalidProviderPayloadError,
    MalformedTurnError,
    MissingExternalIdError,
    MissingTranscriptError,
    UnknownSpeakerRoleError,
)
from eval_ingestion.models import (
    ExternalConversation,
    ExternalProvider,
    ExternalSpeaker,
    ExternalTurn,
)


_ROLE_MAP = {
    "user": ExternalSpeaker.USER,
    "assistant": ExternalSpeaker.AGENT,
    "bot": ExternalSpeaker.AGENT,
}
_EXCLUDED_ROLES = {"system"}


def _required_external_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MissingExternalIdError("Vapi call id is required")
    return value.strip()


def _optional_text(value: object, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InvalidProviderPayloadError(f"Vapi {field_name} must be a non-empty string")
    return value.strip()


def _parse_timestamp(value: object, field_name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InvalidProviderPayloadError(f"Vapi {field_name} must be an ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise InvalidProviderPayloadError(
            f"Vapi {field_name} must be a valid ISO timestamp"
        ) from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InvalidProviderPayloadError(
            f"Vapi {field_name} must include timezone information"
        )
    return parsed.astimezone(timezone.utc)


def _optional_number(value: object, field_name: str) -> float | None:
    if value is None:
        return None
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise MalformedTurnError(
            f"Vapi transcript {field_name} must be a finite non-negative number"
        )
    return float(value)


def _normalize_turn(raw_turn: object, provider_index: int, index: int) -> ExternalTurn | None:
    if not isinstance(raw_turn, Mapping):
        raise MalformedTurnError(
            f"Vapi transcript turn at provider index {provider_index} must be an object"
        )
    role = raw_turn.get("role")
    if not isinstance(role, str) or not role.strip():
        raise MalformedTurnError(
            f"Vapi transcript turn at provider index {provider_index} has no valid role"
        )
    normalized_role = role.strip().lower()
    if normalized_role in _EXCLUDED_ROLES:
        return None
    try:
        speaker = _ROLE_MAP[normalized_role]
    except KeyError as error:
        raise UnknownSpeakerRoleError(
            f"Vapi transcript turn at provider index {provider_index} has an unsupported role"
        ) from error
    text = raw_turn.get("message")
    if not isinstance(text, str) or not text.strip():
        raise MalformedTurnError(
            f"Vapi conversational turn at provider index {provider_index} has no valid message"
        )
    start_offset = _optional_number(raw_turn.get("secondsFromStart"), "secondsFromStart")
    duration_ms = _optional_number(raw_turn.get("duration"), "duration")
    return ExternalTurn(
        index=index,
        speaker=speaker,
        text=text.strip(),
        start_offset_seconds=start_offset,
        duration_seconds=(duration_ms / 1000 if duration_ms is not None else None),
    )


@dataclass(frozen=True, slots=True)
class VapiConversationAdapter:
    """Pure adapter for the verified Vapi completed-call JSON shape."""

    def normalize(self, payload: Mapping[str, object]) -> ExternalConversation:
        if not isinstance(payload, Mapping):
            raise InvalidProviderPayloadError("Vapi payload must be an object")
        external_id = _required_external_id(payload.get("id"))

        status = payload.get("status")
        if status is not None:
            if not isinstance(status, str):
                raise InvalidProviderPayloadError("Vapi status must be a string")
            if status.strip().lower() != "ended":
                raise IncompleteExternalConversationError("Vapi call is not completed")
        elif payload.get("endedAt") is None:
            raise IncompleteExternalConversationError(
                "Vapi call has no completed status or end timestamp"
            )

        raw_messages = payload.get("messages")
        if raw_messages is None:
            raise MissingTranscriptError("Vapi payload has no messages transcript")
        if not isinstance(raw_messages, list):
            raise InvalidProviderPayloadError("Vapi messages transcript must be a list")
        if not raw_messages:
            raise EmptyTranscriptError("Vapi messages transcript is empty")

        turns: list[ExternalTurn] = []
        for provider_index, raw_turn in enumerate(raw_messages):
            turn = _normalize_turn(raw_turn, provider_index, len(turns))
            if turn is not None:
                turns.append(turn)
        if not turns:
            raise EmptyTranscriptError("Vapi transcript has no usable conversation turns")

        started_at = _parse_timestamp(payload.get("startedAt"), "startedAt")
        if started_at is None:
            started_at = _parse_timestamp(payload.get("createdAt"), "createdAt")
        ended_at = _parse_timestamp(payload.get("endedAt"), "endedAt")
        if started_at is not None and ended_at is not None and ended_at < started_at:
            raise InvalidProviderPayloadError("Vapi endedAt must not be before call start")
        duration_seconds = (
            (ended_at - started_at).total_seconds()
            if started_at is not None and ended_at is not None
            else None
        )

        return ExternalConversation(
            provider=ExternalProvider.VAPI,
            external_id=external_id,
            provider_agent_id=_optional_text(payload.get("assistantId"), "assistantId"),
            started_at=started_at,
            ended_at=ended_at,
            duration_seconds=duration_seconds,
            end_reason=_optional_text(payload.get("endedReason"), "endedReason"),
            turns=tuple(turns),
        )
