"""OpenAI Responses API adapter using only the Python standard library."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class LLMConfigurationError(RuntimeError):
    """Raised before a network call when local LLM configuration is incomplete."""


class LLMProviderError(RuntimeError):
    """Raised when a provider response cannot supply structured text."""


@dataclass(frozen=True, slots=True)
class OpenAIResponsesClient:
    api_key: str
    model: str
    timeout_seconds: float = 30.0

    @classmethod
    def from_environment(cls) -> OpenAIResponsesClient:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise LLMConfigurationError("OPENAI_API_KEY is not set. Export it before running run-llm-demo.")
        model = os.environ.get("OPENAI_MODEL", "gpt-5-mini").strip()
        if not model:
            raise LLMConfigurationError("OPENAI_MODEL must not be empty.")
        timeout_text = os.environ.get("OPENAI_TIMEOUT_SECONDS", "30").strip()
        try:
            timeout_seconds = float(timeout_text)
        except ValueError as error:
            raise LLMConfigurationError("OPENAI_TIMEOUT_SECONDS must be a number.") from error
        if timeout_seconds <= 0:
            raise LLMConfigurationError("OPENAI_TIMEOUT_SECONDS must be positive.")
        return cls(api_key=api_key, model=model, timeout_seconds=timeout_seconds)

    def generate_structured(self, *, prompt: str, schema: Mapping[str, object]) -> str:
        payload = {
            "model": self.model,
            "instructions": "Follow the supplied JSON schema exactly.",
            "input": prompt,
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "synthetic_tester_response",
                    "strict": True,
                    "schema": dict(schema),
                }
            },
        }
        request = Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw_payload = response.read().decode("utf-8")
        except HTTPError as error:
            raise LLMProviderError(f"OpenAI request failed with HTTP {error.code}.") from error
        except URLError as error:
            raise LLMProviderError("OpenAI request failed: network error.") from error

        try:
            response_payload = json.loads(raw_payload)
        except json.JSONDecodeError as error:
            raise LLMProviderError("OpenAI returned invalid JSON.") from error
        return _extract_output_text(response_payload)


def _extract_output_text(payload: object) -> str:
    if not isinstance(payload, Mapping):
        raise LLMProviderError("OpenAI response must be a JSON object.")
    output = payload.get("output")
    if not isinstance(output, list):
        raise LLMProviderError("OpenAI response does not contain output items.")
    for item in output:
        if not isinstance(item, Mapping) or item.get("type") != "message":
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, Mapping) and part.get("type") == "output_text":
                text = part.get("text")
                if isinstance(text, str) and text:
                    return text
    raise LLMProviderError("OpenAI response does not contain output text.")
