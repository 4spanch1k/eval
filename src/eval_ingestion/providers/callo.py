"""Normalize a verified Callo successful-call postback without network access."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass

from eval_ingestion.errors import (
    EmptyTranscriptError,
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


_CHANNEL_MAP = {
    0: ExternalSpeaker.AGENT,
    1: ExternalSpeaker.USER,
}


def _required_external_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MissingExternalIdError("Callo ct_call_id is required")
    return value.strip()


def _parse_transcription(value: object) -> list[object]:
    if value is None:
        raise MissingTranscriptError("Callo payload has no ct_transcribing")
    if not isinstance(value, str):
        raise InvalidProviderPayloadError("Callo ct_transcribing must be a JSON string")
    try:
        decoded = json.loads(value)
    except (json.JSONDecodeError, RecursionError) as error:
        raise InvalidProviderPayloadError(
            "Callo ct_transcribing must contain valid JSON"
        ) from error
    if not isinstance(decoded, list):
        raise InvalidProviderPayloadError("Callo ct_transcribing JSON must be a list")
    if not decoded:
        raise EmptyTranscriptError("Callo transcription is empty")
    return decoded


def _required_time(value: object, field_name: str, provider_index: int) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise MalformedTurnError(
            f"Callo transcription item at provider index {provider_index} "
            f"has invalid {field_name}"
        )
    return float(value)


def _normalize_turn(raw_turn: object, provider_index: int) -> tuple[ExternalTurn, float]:
    if not isinstance(raw_turn, Mapping):
        raise MalformedTurnError(
            f"Callo transcription item at provider index {provider_index} must be an object"
        )

    channel = raw_turn.get("channel")
    if not isinstance(channel, int) or isinstance(channel, bool):
        raise MalformedTurnError(
            f"Callo transcription item at provider index {provider_index} has no valid channel"
        )
    try:
        speaker = _CHANNEL_MAP[channel]
    except KeyError as error:
        raise UnknownSpeakerRoleError(
            f"Callo transcription item at provider index {provider_index} "
            "has an unsupported channel"
        ) from error

    text = raw_turn.get("normal_text")
    if not isinstance(text, str) or not text.strip():
        raise MalformedTurnError(
            f"Callo transcription item at provider index {provider_index} "
            "has no valid normal_text"
        )

    start_time = _required_time(raw_turn.get("start_time"), "start_time", provider_index)
    end_time = _required_time(raw_turn.get("end_time"), "end_time", provider_index)
    if end_time < start_time:
        raise MalformedTurnError(
            f"Callo transcription item at provider index {provider_index} "
            "has end_time before start_time"
        )

    return (
        ExternalTurn(
            index=provider_index,
            speaker=speaker,
            text=text,
            start_offset_seconds=start_time,
            duration_seconds=end_time - start_time,
        ),
        end_time,
    )


@dataclass(frozen=True, slots=True)
class CalloConversationAdapter:
    """Pure adapter for the verified Callo successful-call form fields."""

    def normalize(self, payload: Mapping[str, object]) -> ExternalConversation:
        if not isinstance(payload, Mapping):
            raise InvalidProviderPayloadError("Callo payload must be an object")

        external_id = _required_external_id(payload.get("ct_call_id"))
        raw_turns = _parse_transcription(payload.get("ct_transcribing"))

        turns: list[ExternalTurn] = []
        end_times: list[float] = []
        for provider_index, raw_turn in enumerate(raw_turns):
            turn, end_time = _normalize_turn(raw_turn, provider_index)
            turns.append(turn)
            end_times.append(end_time)

        # Callo timing values are offsets from call start, so the greatest
        # observed end_time is the conservative transcript-backed duration.
        return ExternalConversation(
            provider=ExternalProvider.CALLO,
            external_id=external_id,
            provider_agent_id=None,
            started_at=None,
            ended_at=None,
            duration_seconds=max(end_times),
            end_reason=None,
            turns=tuple(turns),
        )
