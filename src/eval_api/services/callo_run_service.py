"""Development application flow from a Callo postback to Eval Run Detail."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from eval_api.models import RunDetailResponse
from eval_api.services.external_run_evaluation import evaluate_external_conversation
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import AgentSpecification, Scenario
from eval_core.interfaces import LLMProvider
from eval_ingestion import ConversationIngestionAdapter, to_eval_conversation
from eval_ingestion.providers import CalloConversationAdapter


CALLO_DEMO_SCENARIO_ID = "status_without_order_number"
CALLO_DEMO_INTERNAL_AGENT_ID = "demo-store-agent"


class CalloRunEvaluationError(RuntimeError):
    """Callo data normalized, but the internal evaluation could not complete."""


@dataclass(frozen=True, slots=True)
class CalloDemoEvaluationContext:
    """Application-owned development context; never derived from Callo data."""

    scenario: Scenario
    specification: AgentSpecification
    internal_agent_id: str


def callo_demo_evaluation_context() -> CalloDemoEvaluationContext:
    return CalloDemoEvaluationContext(
        scenario=demo_scenario_by_id(CALLO_DEMO_SCENARIO_ID),
        specification=demo_agent_specification(),
        internal_agent_id=CALLO_DEMO_INTERNAL_AGENT_ID,
    )


@dataclass(frozen=True, slots=True)
class CalloRunService:
    """Orchestrate one already-decoded successful Callo postback evaluation."""

    provider: LLMProvider | None = None
    provider_factory: Callable[[], LLMProvider] | None = None
    adapter: ConversationIngestionAdapter = field(default_factory=CalloConversationAdapter)
    context: CalloDemoEvaluationContext = field(
        default_factory=callo_demo_evaluation_context
    )

    def evaluate_postback(
        self,
        payload: Mapping[str, object],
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
                scenario=self.context.scenario,
                specification=self.context.specification,
                internal_agent_id=self.context.internal_agent_id,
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
