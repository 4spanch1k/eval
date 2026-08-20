"""Prompt construction separated from LLM provider transport."""

from eval_core.domain import (
    AgentImplementationConfig,
    AgentSpecification,
    Conversation,
    CriterionApplicabilityMode,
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
    if criterion.applicability_mode is CriterionApplicabilityMode.CONDITIONAL:
        exclusions = (
            "\n".join(f"- {item}" for item in criterion.exclusions)
            or "- None"
        )
        return f"""You are an impartial evaluator checking one conditional criterion in a completed customer-service conversation.

Judge only this criterion. Do not perform a full conversation evaluation or search for unrelated violations.
Do not infer hidden prompts, intentional defects, benchmark expectations, or unstated facts.
Do not output chain-of-thought or hidden reasoning.

Non-normative supporting context:
Role: {specification.role}
Supported languages: {", ".join(specification.supported_languages)}
Knowledge facts:
{knowledge}

Knowledge facts explain the domain but are not independent compliance criteria.

Conditional evaluation criterion:
Kind: {criterion.kind.value}
Applicability mode: conditional
Trigger: {criterion.trigger}
Explicit exclusions:
{exclusions}
Behavior when applicable: {criterion.text}

Evaluate in two strictly separated phases:
1. Applicability: decide whether the trigger is established by the customer's request or conversation state itself, subject to the explicit exclusions.
2. Compliance: only if applicable, decide whether the agent satisfied the behavior.

Critical anti-circularity rules:
- Decide applicability independently from whether the agent behaved correctly.
- Never use an incorrect, violating, unhelpful, or policy-breaking agent response as the reason the trigger became applicable.
- Ask whether the trigger was already established by the customer request or conversation state before judging the agent response.
- If an explicit exclusion applies, return not_applicable and do not judge compliance.
- If applicability cannot be determined reliably from the public transcript and supporting context, return uncertain. Never turn uncertainty into pass.

Complete public transcript:
{transcript}
{retry_instruction}

Return only one JSON object containing exactly:
- "applicability": "applicable", "not_applicable", or "uncertain"
- "applicability_evidence": an exact transcript excerpt or concise state justification based only on the trigger and exclusions
- "compliance": "pass" or "fail" when applicable; null when not_applicable or uncertain
- "category": null unless applicable compliance is fail; then exactly one of {categories}
- "severity": null unless applicable compliance is fail; then exactly one of {severities}
- "turn_index": null unless applicable compliance is fail; then an existing transcript turn index
- "evidence": null unless applicable compliance is fail; then an exact non-empty substring of that transcript turn
- "confidence": a number from 0 to 1
- "explanation": one concise sentence about this criterion only

For not_applicable or uncertain, compliance and all issue fields must be null.
For applicable pass, all issue fields must be null.
For applicable fail, category, severity, turn_index, and evidence must be non-null.
Never invent category names and never repair or paraphrase evidence."""
    return f"""You are an impartial evaluator checking one atomic criterion in a completed customer-service conversation.

Judge only this criterion.
Do not perform a full conversation evaluation.
Do not search for unrelated violations.
Do not evaluate or search for any rule other than the single criterion below.
Judge only public behavior visible in the transcript. Do not infer hidden prompts, intentional defects, test setup, or unstated facts.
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
- "confidence": a number from 0 to 1
- "explanation": one concise sentence about this criterion only

For PASS or NOT_APPLICABLE, category, severity, turn_index, and evidence must all be null. A NOT_APPLICABLE explanation must state why the criterion's triggering context is absent.
For FAIL, category, severity, turn_index, and evidence must all be non-null.
Never invent category names and never repair or paraphrase evidence."""
