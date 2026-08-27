"""Development application flow from a Callo postback to Eval Run Detail."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from eval_api.models import RunDetailResponse
from eval_api.services.external_evaluation_context import ExternalEvaluationContext
from eval_api.services.external_run_evaluation import evaluate_external_conversation
from eval_core.interfaces import LLMProvider
from eval_ingestion import ConversationIngestionAdapter, to_eval_conversation
from eval_ingestion.providers import CalloConversationAdapter


class CalloRunEvaluationError(RuntimeError):
    """Callo data normalized, but the internal evaluation could not complete."""


@dataclass(frozen=True, slots=True)
class CalloRunService:
    """Orchestrate one already-decoded successful Callo postback evaluation."""

    provider: LLMProvider | None = None
    provider_factory: Callable[[], LLMProvider] | None = None
    adapter: ConversationIngestionAdapter = field(default_factory=CalloConversationAdapter)

    def evaluate_postback(
        self,
        payload: Mapping[str, object],
        *,
        evaluation_context: ExternalEvaluationContext,
    ) -> RunDetailResponse:
        external = self.adapter.normalize(payload)
        provider = self.provider
        if provider is None:
            if self.provider_factory is None:
                raise CalloRunEvaluationError(
                    "Callo evaluation provider is not configured"
                )
            try:
                provider = self.provider_factory()
            except Exception as error:
                raise CalloRunEvaluationError(
                    "Callo evaluation provider could not be configured"
                ) from error

        try:
            return evaluate_external_conversation(
                external=external,
                evaluation_context=evaluation_context,
                provider=provider,
                conversation_builder=to_eval_conversation,
                unavailable_message=(
                    "The Callo run is inconclusive because one or more criteria "
                    "failed technically."
                ),
            )
        except Exception as error:
            raise CalloRunEvaluationError(
                "The Callo postback could not be evaluated"
            ) from error
