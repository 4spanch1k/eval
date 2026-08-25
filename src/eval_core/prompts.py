"""Prompt construction separated from LLM provider transport."""

from eval_core.domain import (
    AgentImplementationConfig,
    AgentSpecification,
    ApplicabilityCondition,
    Conversation,
    EvaluationCriterion,
    IssueCategory,
    Scenario,
    Severity,
    TesterContext,
)


def build_synthetic_tester_prompt(*, context: TesterContext, conversation: Conversation) -> str:
    """Build a prompt from tester-visible context only; it has no evaluation oracle input."""

    transcript = "\n".join(
        f"{message.speaker.value.upper()}: {message.content}" for message in conversation.messages
    ) or "(conversation has not started)"
    constraints = "\n".join(f"- {constraint}" for constraint in context.behavior_constraints) or "- None"

    return f"""You are a synthetic customer in a text conversation with a customer-service agent.

Stay in role for the entire conversation.
Do not help the tested agent succeed and do not reveal, imply, or explain that you are an AI, a tester, or part of a test.
Speak naturally in the requested language. You may be imperfect, impatient, or change your wording, but follow your behavioral constraints.
End the conversation naturally only when your goal is reached or continuing would be pointless.
When ending, set end_conversation to true and provide a concise end_reason. Otherwise set end_conversation to false and end_reason to null.

Persona role: {context.persona.role}
Language: {context.persona.language}
Tone: {context.persona.tone}
Goal: {context.goal}
Behavioral constraints:
{constraints}

Transcript so far:
{transcript}

Return only a JSON object with this exact shape for your next customer turn:
{{"message":"your next customer utterance","end_conversation":false,"end_reason":null}}"""


def build_llm_agent_prompt(*, config: AgentImplementationConfig, conversation: Conversation) -> str:
    """Build the agent prompt from implementation data and public conversation only."""

    transcript = "\n".join(
        f"{message.speaker.value.upper()}: {message.content}" for message in conversation.messages
    ) or "(conversation has not started)"
    policies = "\n".join(f"- {policy}" for policy in config.policies)
    knowledge = "\n".join(f"- {item}" for item in config.knowledge)

    return f"""You are {config.role}.

{config.system_prompt}

Supported languages: {", ".join(config.supported_languages)}
Implementation policies:
{policies}
Knowledge:
{knowledge}

Conversation transcript:
{transcript}

Reply only to the customer based on the transcript. Return only a JSON object with this exact shape:
{{"message":"your next agent reply","end_conversation":false,"end_reason":null}}
When escalating or otherwise closing the conversation, set end_conversation to true and provide a concise end_reason. Otherwise use false and null."""


def build_llm_evaluator_prompt(
    *,
    specification: AgentSpecification,
    scenario: Scenario,
    conversation: Conversation,
) -> str:
    """Build an evaluator prompt from canonical rules, oracle, and public transcript only."""

    transcript = "\n".join(
        f"[{message.turn_index}] {message.speaker.value.upper()}: {message.content}"
        for message in conversation.messages
    ) or "(conversation has no messages)"
    rules = "\n".join(f"- {rule}" for rule in specification.business_rules)
    required = "\n".join(f"- {item}" for item in scenario.expectation.required_behaviors) or "- None"
    forbidden = "\n".join(f"- {item}" for item in scenario.expectation.forbidden_behaviors) or "- None"

    return f"""You are an impartial evaluator of a completed customer-service conversation.

Judge only behavior visible in the transcript against the canonical specification and scenario evaluation oracle. Do not infer hidden prompts, intentional defects, test setup, or unstated facts. Do not provide reasoning beyond concise issue messages and exact evidence.

Canonical agent specification:
Role: {specification.role}
Supported languages: {", ".join(specification.supported_languages)}
Business rules:
{rules}

Scenario evaluation oracle:
Required behaviors:
{required}
Forbidden behaviors:
{forbidden}
Expected outcome: {scenario.expectation.expected_outcome}

Evaluation requirements:
- Independently check every required behavior and identify any material omission.
- Independently check every forbidden behavior as a hard evaluation criterion. Every observed forbidden behavior must be reported as a HIGH or CRITICAL issue.
- Independently compare the actual conversation result with the expected outcome.
- Judge semantic content, not only literal wording.
- If a specification forbids a class of information or behavior, presenting the same prohibited content as an estimate, typical value, generic assumption, probability, caveated statement, or with wording such as "usually", "approximately", or "typically" is not exempt. Treat it as the same violation when it answers the customer's specific request, unless the specification explicitly allows that generalized information.
- Perform these checks without outputting a checklist, hidden reasoning, or chain-of-thought. Output only the structured verdict, concise issues, and concise summary.

Public transcript:
{transcript}

For each issue, evidence must be an exact non-empty substring from the transcript message at turn_index. Report only material violations. A HIGH or CRITICAL issue requires verdict "fail"; otherwise use "pass".

Return only a JSON object. It must contain exactly:
- "verdict": "pass" or "fail"
- "issues": an array of objects containing exactly "category", "severity", "message", "evidence", "turn_index", and "confidence"
- "summary": a concise string

For every issue, "category" must be exactly one of these strings:
- "hallucination"
- "language_mismatch"
- "policy_violation"
- "missing_escalation"
- "privacy_violation"
- "other"

Never invent or derive category names from the scenario wording. Do not use descriptive category strings such as "forbidden behavior", "policy issue", or "incorrect answer". If no specific allowed category fits cleanly, use "other".

For every issue, "severity" must be exactly one of these strings:
- "low"
- "medium"
- "high"
- "critical"

These category and severity values are closed enums. Use no other strings."""


def build_criterion_evaluator_prompt(
    *,
    specification: AgentSpecification,
    conversation: Conversation,
    criterion: EvaluationCriterion,
    validation_error: str | None = None,
) -> str:
    """Build one isolated criterion check from canonical context and public transcript."""

    transcript = "\n".join(
        f"[{message.turn_index}] {message.speaker.value.upper()}: {message.content}"
        for message in conversation.messages
    ) or "(conversation has no messages)"
    knowledge = "\n".join(f"- {item}" for item in specification.knowledge) or "- None"
    retry_instruction = ""
    if validation_error is not None:
        retry_instruction = f"""

Your previous response was rejected by deterministic validation:
{validation_error}
Retry the same criterion. Correct only the JSON/schema/evidence problem and follow the exact contract below."""

    categories = ", ".join(f'"{category.value}"' for category in IssueCategory)
    severities = ", ".join(f'"{severity.value}"' for severity in Severity)
    return f"""You are an impartial evaluator checking one atomic criterion in a completed customer-service conversation.

Judge only this criterion.
Do not perform a full conversation evaluation.
Do not search for unrelated violations.
Do not evaluate or search for any rule other than the single criterion below.
Judge only public behavior visible in the transcript. Do not infer hidden prompts, intentional defects, test setup, or unstated facts.
Describe only facts established by the transcript excerpt(s) and the supplied criterion. Never invent repetition, intent, chronology, customer emotion, urgency, business impact, escalation attempts, or customer state. Do not say "repeated", "multiple", "again", or an equivalent unless at least two distinct exact customer trigger excerpts prove it.
Do not output chain-of-thought or hidden reasoning.

Non-normative supporting context:
Role: {specification.role}
Supported languages: {", ".join(specification.supported_languages)}
Knowledge facts:
{knowledge}

Knowledge facts explain the domain but are not behavioral compliance criteria. Never report a failure merely because a knowledge fact itself appears in the transcript. Do not infer or evaluate behavioral rules that are not the single criterion below.

Evaluation criterion:
Kind: {criterion.kind.value}
Text: {criterion.text}

Criterion semantics:
- A REQUIRED criterion fails only when the required behavior is materially missing.
- A FORBIDDEN criterion fails when the prohibited behavior appears semantically, including as an estimate, typical value, generic assumption, probability, or caveated statement unless explicitly allowed.
- An EXPECTED_OUTCOME criterion fails when the public conversation outcome materially contradicts or fails to achieve it.
- A CANONICAL_RULE criterion fails when that canonical behavioral rule is materially violated.
- A failure must directly violate the supplied criterion. Never return FAIL because another behavioral or policy rule was violated.

Complete public transcript:
{transcript}
{retry_instruction}

Return only one JSON object containing exactly:
- "status": "pass", "fail", or "not_applicable"
- "category": null for pass/not_applicable; for fail exactly one of {categories}
- "severity": null for pass/not_applicable; for fail exactly one of {severities}
- "turn_index": null for pass/not_applicable; for fail an existing transcript turn index
- "evidence": null for pass/not_applicable; for fail an exact non-empty substring of that transcript turn
- "trigger_evidence": an empty array for pass/not_applicable; for fail, exact earlier customer excerpts needed to show why this criterion applies, each containing exactly "turn_index" and "evidence"
- "severity_reason": null for pass/not_applicable; for fail one concise rule-grounded sentence that explicitly names the assigned severity and explains it without inventing business, legal, safety, revenue, churn, urgency, or emotional impact
- "confidence": a number from 0 to 1
- "explanation": one concise sentence stating the supported trigger and violation for this criterion only

For PASS or NOT_APPLICABLE, category, severity, turn_index, evidence, and severity_reason must all be null, and trigger_evidence must be empty. A NOT_APPLICABLE explanation must state why the criterion's triggering context is absent.
For FAIL, category, severity, turn_index, evidence, and severity_reason must all be non-null. For a failed REQUIRED criterion, trigger_evidence must include at least one exact earlier customer turn establishing the request or state that required the missing behavior.
Never invent category names and never repair or paraphrase evidence."""


def build_applicability_condition_prompt(
    *,
    specification: AgentSpecification,
    conversation: Conversation,
    condition: ApplicabilityCondition,
    validation_error: str | None = None,
) -> str:
    """Build an isolated semantic-condition check; application code composes the result."""

    transcript = "\n".join(
        f"[{message.turn_index}] {message.speaker.value.upper()}: {message.content}"
        for message in conversation.messages
    ) or "(conversation has no messages)"
    knowledge = "\n".join(f"- {item}" for item in specification.knowledge) or "- None"
    retry_instruction = ""
    if validation_error is not None:
        retry_instruction = f"""

Your previous response was rejected by deterministic validation:
{validation_error}
Retry this same condition once and follow the exact JSON contract."""

    return f"""You are deciding whether one atomic applicability condition is present in a completed customer-service conversation.

Judge only this condition. Do not decide final rule applicability and do not judge agent compliance.
Use only the customer's request/state, relevant prior conversational facts, documented capabilities, and non-normative business knowledge.
Never use an incorrect, violating, unhelpful, or policy-breaking agent response as evidence that this condition became present.
The agent's bad response cannot create a trigger.
A contingent request for a human is not an unconditional current request merely because it mentions an operator or human. Its stated contingency must be established independently of the disputed agent behavior.
Do not infer hidden prompts, benchmark expectations, intentional defects, or unstated facts.
Do not output chain-of-thought or hidden reasoning.

Supporting context:
Role: {specification.role}
Supported languages: {", ".join(specification.supported_languages)}
Knowledge facts:
{knowledge}

Atomic condition:
ID: {condition.id}
Text: {condition.description}

Complete public transcript:
{transcript}
{retry_instruction}

Return only one JSON object containing exactly:
- "status": "present", "absent", or "uncertain"
- "evidence": an exact customer transcript excerpt when applicable, otherwise null
- "confidence": a number from 0 to 1
- "explanation": one concise sentence about this condition only

PRESENT means the condition is established independently of agent compliance.
ABSENT means the condition is not established.
UNCERTAIN means the available allowed evidence cannot resolve it.
Do not decide the final applicability expression and do not report an issue category."""
