"""Shared application orchestration for normalized external conversations."""

from __future__ import annotations

from collections.abc import Callable

from eval_api.models import RunDetailResponse, RunStatus, RunSummaryResponse
from eval_api.services.external_evaluation_context import ExternalEvaluationContext
from eval_api.services.projection import (
    RunEvaluationUnavailableError,
    project_conversation,
)
from eval_core.criterion_evaluator import CriterionLLMEvaluator
from eval_core.domain import Conversation, EvaluationStatus
from eval_core.interfaces import LLMProvider
from eval_ingestion import ExternalConversation


ConversationBuilder = Callable[..., Conversation]


def evaluate_external_conversation(
    *,
    external: ExternalConversation,
    evaluation_context: ExternalEvaluationContext,
    provider: LLMProvider,
    conversation_builder: ConversationBuilder,
    unavailable_message: str,
) -> RunDetailResponse:
    """Evaluate normalized public conversation data and project the shared DTO."""

    conversation = conversation_builder(
        external,
        scenario_id=evaluation_context.scenario.id,
        internal_agent_id=evaluation_context.internal_agent_id,
    )
    run = CriterionLLMEvaluator(provider=provider).evaluate_run(
        scenario=evaluation_context.scenario,
        specification=evaluation_context.specification,
        conversation=conversation,
    )
    if run.evaluation_result is None:
        raise RunEvaluationUnavailableError(unavailable_message)

    projected = project_conversation(
        run=run,
        conversation=conversation,
        scenario_name=evaluation_context.scenario.name,
    )
    passed = int(projected.verdict is EvaluationStatus.PASS)
    failed = int(projected.verdict is EvaluationStatus.FAIL)
    return RunDetailResponse(
        id=f"run:{conversation.id}",
        status=RunStatus.COMPLETED if run.complete else RunStatus.INCOMPLETE,
        started_at=external.started_at,
        completed_at=external.ended_at,
        summary=RunSummaryResponse(total=1, passed=passed, failed=failed),
        conversations=(projected,),
    )
