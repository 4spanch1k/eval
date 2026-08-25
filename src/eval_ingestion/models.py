"""Immutable provider-neutral transport models for external conversations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ExternalProvider(StrEnum):
    VAPI = "vapi"
    CALLO = "callo"


class ExternalSpeaker(StrEnum):
    USER = "user"
    AGENT = "agent"


def _require_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} must not be empty")
    return normalized


def _require_optional_text(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    return _require_text(value, field_name)


def _require_preserved_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty")
    return value


def _require_non_negative_number(
    value: float | None,
    field_name: str,
) -> float | None:
    if value is None:
        return None
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{field_name} must be a finite non-negative number")
    return float(value)


def _require_aware_datetime(
    value: datetime | None,
    field_name: str,
) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime or None")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include timezone information")
    return value


@dataclass(frozen=True, slots=True)
class ExternalTurn:
    index: int
    speaker: ExternalSpeaker
    text: str
    start_offset_seconds: float | None = None
    duration_seconds: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.index, int) or isinstance(self.index, bool) or self.index < 0:
            raise ValueError("index must be a non-negative integer")
        if not isinstance(self.speaker, ExternalSpeaker):
            raise TypeError("speaker must be an ExternalSpeaker")
        object.__setattr__(self, "text", _require_preserved_text(self.text, "text"))
        object.__setattr__(
            self,
            "start_offset_seconds",
            _require_non_negative_number(
                self.start_offset_seconds,
                "start_offset_seconds",
            ),
        )
        object.__setattr__(
            self,
            "duration_seconds",
            _require_non_negative_number(self.duration_seconds, "duration_seconds"),
        )


@dataclass(frozen=True, slots=True)
class ExternalConversation:
    provider: ExternalProvider
    external_id: str
    turns: tuple[ExternalTurn, ...]
    provider_agent_id: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: float | None = None
    end_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ExternalProvider):
            raise TypeError("provider must be an ExternalProvider")
        object.__setattr__(self, "external_id", _require_text(self.external_id, "external_id"))
        object.__setattr__(
            self,
            "provider_agent_id",
            _require_optional_text(self.provider_agent_id, "provider_agent_id"),
        )
        object.__setattr__(
            self,
            "end_reason",
            _require_optional_text(self.end_reason, "end_reason"),
        )
        started_at = _require_aware_datetime(self.started_at, "started_at")
        ended_at = _require_aware_datetime(self.ended_at, "ended_at")
        if started_at is not None and ended_at is not None and ended_at < started_at:
            raise ValueError("ended_at must not be before started_at")
        object.__setattr__(self, "started_at", started_at)
        object.__setattr__(self, "ended_at", ended_at)
        object.__setattr__(
            self,
            "duration_seconds",
            _require_non_negative_number(self.duration_seconds, "duration_seconds"),
        )
        turns = tuple(self.turns)
        if not turns:
            raise ValueError("turns must not be empty")
        if not all(isinstance(turn, ExternalTurn) for turn in turns):
            raise TypeError("turns must contain ExternalTurn values")
        if tuple(turn.index for turn in turns) != tuple(range(len(turns))):
            raise ValueError("turns must have contiguous indices starting at 0")
        object.__setattr__(self, "turns", turns)
