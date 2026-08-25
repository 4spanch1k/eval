"""Development application flow from completed Vapi JSON to Eval Run Detail."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from eval_api.clients import VapiCallClient, VapiConfigurationError
from eval_api.models import RunDetailResponse, RunStatus, RunSummaryResponse
from eval_api.services.projection import (
    RunEvaluationUnavailableError,
    project_conversation,
)
from eval_core.criterion_evaluator import CriterionLLMEvaluator
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import AgentSpecification, EvaluationStatus, Scenario
from eval_core.interfaces import LLMProvider
from eval_ingestion import ConversationIngestionAdapter, to_eval_conversation
from eval_ingestion.errors import InvalidProviderPayloadError
from eval_ingestion.providers import VapiConversationAdapter


VAPI_DEMO_SCENARIO_ID = "status_without_order_number"
VAPI_DEMO_INTERNAL_AGENT_ID = "demo-store-agent"


@dataclass(frozen=True, slots=True)
class VapiDemoEvaluationContext:
    """Application-owned development context; never derived from provider data."""

    scenario: Scenario
    specification: AgentSpecification
    internal_agent_id: str


def vapi_demo_evaluation_context() -> VapiDemoEvaluationContext:
    return VapiDemoEvaluationContext(
        scenario=demo_scenario_by_id(VAPI_DEMO_SCENARIO_ID),
        specification=demo_agent_specification(),
        internal_agent_id=VAPI_DEMO_INTERNAL_AGENT_ID,
    )


@dataclass(frozen=True, slots=True)
class VapiRunService:
    """Orchestrate one already-obtained completed Vapi call evaluation."""

    provider: LLMProvider | None = None
    provider_factory: Callable[[], LLMProvider] | None = None
    call_client: VapiCallClient | None = None
    adapter: ConversationIngestionAdapter = field(
        default_factory=VapiConversationAdapter
    )
    context: VapiDemoEvaluationContext = field(
        default_factory=vapi_demo_evaluation_context
    )

    def evaluate_call_id(self, call_id: str) -> RunDetailResponse:
        """Fetch one Vapi call, then reuse the completed-payload evaluation flow."""

        if self.call_client is None:
            raise VapiConfigurationError("Vapi call fetching is not configured")
        return self.evaluate_completed_call(self.call_client.get_call(call_id))

    def evaluate_completed_call(self, payload: object) -> RunDetailResponse:
        if not isinstance(payload, Mapping):
            raise InvalidProviderPayloadError("Vapi payload must be an object")

        external = self.adapter.normalize(payload)
        conversation = to_eval_conversation(
            external,
            scenario_id=self.context.scenario.id,
            internal_agent_id=self.context.internal_agent_id,
        )
        provider = self.provider
        if provider is None:
            if self.provider_factory is None:
                raise RuntimeError("Vapi evaluation provider is not configured")
            provider = self.provider_factory()
        run = CriterionLLMEvaluator(provider=provider).evaluate_run(
            scenario=self.context.scenario,
            specification=self.context.specification,
            conversation=conversation,
        )
        if run.evaluation_result is None:
            raise RunEvaluationUnavailableError(
                "The Vapi run is inconclusive because one or more criteria failed technically."
            )

        projected = project_conversation(
            run=run,
            conversation=conversation,
            scenario_name=self.context.scenario.name,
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
