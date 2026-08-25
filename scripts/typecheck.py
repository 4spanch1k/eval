"""Validate public type contracts with the Python standard library."""

from __future__ import annotations

import inspect
import sys
from dataclasses import is_dataclass
from pathlib import Path
from typing import get_type_hints


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from eval_core.domain import models
from eval_core.interfaces.agent import AgentAdapter
from eval_core.interfaces.evaluator import Evaluator
from eval_core.interfaces.llm import LLMProvider
from eval_core.interfaces.tester import SyntheticTester
from eval_api.clients import VapiCallClient
from eval_ingestion.interfaces import ConversationIngestionAdapter
from eval_ingestion.models import ExternalConversation, ExternalTurn


DOMAIN_MODELS = (
    models.Agent,
    models.AgentImplementationConfig,
    models.AgentSpecification,
    models.AgentResponse,
    models.Conversation,
    models.ConversationResult,
    models.CriterionEvaluationResult,
    models.EvaluatorBenchmarkTruth,
    models.Evaluation,
    models.EvaluationCriterion,
    models.EvaluationIssue,
    models.EvaluationResult,
    models.GeneratedTurn,
    models.FrozenTranscriptFixture,
    models.Issue,
    models.KnownBug,
    models.Message,
    models.RegressionRecord,
    models.Scenario,
    models.ScenarioExpectation,
    models.ScenarioPersona,
    models.ScoreCard,
    models.TestCaseResult,
    models.TestRun,
    models.TestSuite,
    models.TesterContext,
    models.TesterResponse,
    ExternalConversation,
    ExternalTurn,
)
PORTS = (
    AgentAdapter,
    SyntheticTester,
    Evaluator,
    LLMProvider,
    ConversationIngestionAdapter,
    VapiCallClient,
)


def check_method_annotations(protocol: type[object]) -> list[str]:
    errors: list[str] = []
    for name, member in inspect.getmembers(protocol, inspect.isfunction):
        if name.startswith("_"):
            continue
        signature = inspect.signature(member)
        hints = get_type_hints(member)
        if "return" not in hints:
            errors.append(f"{protocol.__name__}.{name} has no return annotation")
        for parameter in signature.parameters.values():
            if parameter.name in {"self", "cls"}:
                continue
            if parameter.name not in hints:
                errors.append(f"{protocol.__name__}.{name}.{parameter.name} has no type annotation")
    return errors


def main() -> int:
    errors: list[str] = []
    for model in DOMAIN_MODELS:
        if not is_dataclass(model):
            errors.append(f"{model.__name__} must be a dataclass")
        try:
            get_type_hints(model)
        except (NameError, TypeError) as error:
            errors.append(f"{model.__name__} has unresolved type hints: {error}")

    for protocol in PORTS:
        if not getattr(protocol, "_is_protocol", False):
            errors.append(f"{protocol.__name__} must be a Protocol")
        errors.extend(check_method_annotations(protocol))

    if errors:
        print("Type-contract validation failed:", *errors, sep="\n- ")
        return 1

    print("Type-contract validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
