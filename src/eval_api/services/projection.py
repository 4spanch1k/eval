"""Shared projection from eval_core criterion runs to product API DTOs."""

from __future__ import annotations

from eval_api.models import (
    ConversationResultResponse,
    EvidenceKind,
    EvidenceResponse,
    IssueResponse,
)
from eval_core.criterion_evaluator import CriterionEvaluationRun
from eval_core.domain import Conversation


class RunEvaluationUnavailableError(RuntimeError):
    """Raised when technical criterion failures leave no safe product verdict."""


def project_conversation(
    *,
    run: CriterionEvaluationRun,
    conversation: Conversation,
    scenario_name: str,
) -> ConversationResultResponse:
    """Project one evaluated conversation without exposing evaluator internals."""

    result = run.evaluation_result
    if result is None:
        raise RunEvaluationUnavailableError("The conversation has no safe evaluation result.")

    provenance_by_issue = {item.issue: item for item in run.issue_provenance}
    issues: list[IssueResponse] = []
    for index, issue in enumerate(result.issues):
        message = conversation.messages[issue.turn_index]
        provenance = provenance_by_issue.get(issue)
        criterion = provenance.source_criteria[0] if provenance is not None else None
        source_results = provenance.source_results if provenance is not None else ()
        trigger_evidence: list[EvidenceResponse] = []
        seen_triggers: set[tuple[int, str]] = set()
        for source_result in source_results:
            for trigger in source_result.trigger_evidence:
                identity = (trigger.turn_index, trigger.evidence)
                if identity in seen_triggers:
                    continue
                seen_triggers.add(identity)
                trigger_message = conversation.messages[trigger.turn_index]
                trigger_evidence.append(
                    EvidenceResponse(
                        turn_index=trigger.turn_index,
                        speaker=trigger_message.speaker,
                        text=trigger.evidence,
                        kind=EvidenceKind.TRIGGER,
                    )
                )
        source_result = source_results[0] if source_results else None
        issues.append(
            IssueResponse(
                id=f"{conversation.id}:issue:{index}",
                category=issue.category,
                severity=issue.severity,
                message=issue.category.value.replace("_", " ").title(),
                explanation=issue.message,
                severity_reason=(
                    source_result.severity_reason
                    if source_result is not None
                    else None
                ),
                evidence=(
                    *trigger_evidence,
                    EvidenceResponse(
                        turn_index=issue.turn_index,
                        speaker=message.speaker,
                        text=issue.evidence,
                        kind=EvidenceKind.VIOLATION,
                    ),
                ),
                criterion_id=(
                    criterion.semantic_id.value
                    if criterion is not None and criterion.semantic_id is not None
                    else None
                ),
                criterion_text=criterion.text if criterion is not None else None,
            )
        )

    return ConversationResultResponse(
        id=conversation.id,
        name=scenario_name,
        verdict=result.verdict,
        complete=run.complete,
        issues=tuple(issues),
        provider_calls=run.call_stats.total_provider_calls,
    )
