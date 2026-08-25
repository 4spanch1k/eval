"""Core-backed application service for the first Run Detail projection."""

from __future__ import annotations

from dataclasses import dataclass

from eval_api.models import RunDetailResponse, RunStatus, RunSummaryResponse
from eval_api.services.projection import (
    RunEvaluationUnavailableError,
    project_conversation,
)
from eval_core.benchmarks import (
    STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID,
    frozen_evaluator_fixture_by_id,
)
from eval_core.criterion_evaluator import CriterionLLMEvaluator
from eval_core.demo import demo_agent_specification, demo_scenario_by_id
from eval_core.domain import Conversation, ConversationStatus, EvaluationStatus
from eval_core.interfaces import LLMProvider


@dataclass(frozen=True, slots=True)
class RunService:
    provider: LLMProvider
    demo_fixture_id: str = STATUS_WITHOUT_ORDER_NUMBER_FIXTURE_ID

    def get_demo_run(self) -> RunDetailResponse:
        """Evaluate one frozen public transcript and project it for the product UI."""

        fixture = frozen_evaluator_fixture_by_id(self.demo_fixture_id)
        scenario = demo_scenario_by_id(fixture.scenario_id)
        conversation = Conversation(
            id=f"api:{fixture.id}",
            scenario_id=fixture.scenario_id,
            agent_id=fixture.agent_id,
            messages=fixture.messages,
            status=ConversationStatus.COMPLETED,
        )
        run = CriterionLLMEvaluator(provider=self.provider).evaluate_run(
            scenario=scenario,
            specification=demo_agent_specification(),
            conversation=conversation,
        )
        if run.evaluation_result is None:
            raise RunEvaluationUnavailableError(
                "The demo run is inconclusive because one or more criteria failed technically."
            )

        projected = project_conversation(
            run=run,
            conversation=conversation,
            scenario_name=scenario.name,
        )
        passed = int(projected.verdict is EvaluationStatus.PASS)
        failed = int(projected.verdict is EvaluationStatus.FAIL)
        return RunDetailResponse(
            id=f"demo-run:{fixture.id}",
            status=RunStatus.COMPLETED if run.complete else RunStatus.INCOMPLETE,
            summary=RunSummaryResponse(total=1, passed=passed, failed=failed),
            conversations=(projected,),
        )
