"""Development application flow from completed Vapi JSON to Eval Run Detail."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from eval_api.clients import VapiCallClient, VapiConfigurationError
from eval_api.models import RunDetailResponse
from eval_api.services.external_evaluation_context import ExternalEvaluationContext
from eval_api.services.external_run_evaluation import evaluate_external_conversation
from eval_core.interfaces import LLMProvider
from eval_ingestion import ConversationIngestionAdapter, to_eval_conversation
from eval_ingestion.errors import InvalidProviderPayloadError
from eval_ingestion.providers import VapiConversationAdapter


@dataclass(frozen=True, slots=True)
class VapiRunService:
    """Orchestrate one already-obtained completed Vapi call evaluation."""

    provider: LLMProvider | None = None
    provider_factory: Callable[[], LLMProvider] | None = None
    call_client: VapiCallClient | None = None
    adapter: ConversationIngestionAdapter = field(
        default_factory=VapiConversationAdapter
    )

    def evaluate_call_id(
        self,
        call_id: str,
        *,
        evaluation_context: ExternalEvaluationContext,
    ) -> RunDetailResponse:
        """Fetch one Vapi call, then reuse the completed-payload evaluation flow."""

        if self.call_client is None:
            raise VapiConfigurationError("Vapi call fetching is not configured")
        return self.evaluate_completed_call(
            self.call_client.get_call(call_id),
            evaluation_context=evaluation_context,
        )

    def evaluate_completed_call(
        self,
        payload: object,
        *,
        evaluation_context: ExternalEvaluationContext,
    ) -> RunDetailResponse:
        if not isinstance(payload, Mapping):
            raise InvalidProviderPayloadError("Vapi payload must be an object")

        external = self.adapter.normalize(payload)
        provider = self.provider
        if provider is None:
            if self.provider_factory is None:
                raise RuntimeError("Vapi evaluation provider is not configured")
            provider = self.provider_factory()
        return evaluate_external_conversation(
            external=external,
            evaluation_context=evaluation_context,
            provider=provider,
            conversation_builder=to_eval_conversation,
            unavailable_message=(
                "The Vapi run is inconclusive because one or more criteria failed technically."
            ),
        )
