"""Explicit product-facing response models for the HTTP API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from eval_core.domain import EvaluationStatus, IssueCategory, MessageSpeaker, Severity


class RunStatus(StrEnum):
    COMPLETED = "completed"
    INCOMPLETE = "incomplete"


class EvidenceKind(StrEnum):
    TRIGGER = "trigger"
    VIOLATION = "violation"


class ApiModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class HealthResponse(ApiModel):
    status: str = "ok"


class EvaluationContextSummaryResponse(ApiModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)


class EvidenceResponse(ApiModel):
    turn_index: int = Field(ge=0)
    speaker: MessageSpeaker
    text: str = Field(min_length=1)
    kind: EvidenceKind = EvidenceKind.VIOLATION


class IssueResponse(ApiModel):
    id: str = Field(min_length=1)
    category: IssueCategory
    severity: Severity
    message: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    severity_reason: str | None = Field(default=None, min_length=1)
    evidence: tuple[EvidenceResponse, ...]
    criterion_id: str | None = None
    criterion_text: str | None = None


class ConversationResultResponse(ApiModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    verdict: EvaluationStatus
    complete: bool
    issues: tuple[IssueResponse, ...]
    provider_calls: int | None = Field(default=None, ge=0)


class RunSummaryResponse(ApiModel):
    total: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)


class RunDetailResponse(ApiModel):
    id: str = Field(min_length=1)
    status: RunStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    summary: RunSummaryResponse
    conversations: tuple[ConversationResultResponse, ...]
