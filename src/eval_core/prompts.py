"""Prompt construction separated from LLM provider transport."""

from eval_core.domain import Conversation, TesterContext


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
