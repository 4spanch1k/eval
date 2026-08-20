"""DeepSeek chat-completions adapter using only the Python standard library."""

from __future__ import annotations

import json
import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from eval_core.providers.errors import (
    LLMConfigurationError,
    LLMProviderError,
    LLMProviderTransientError,
)


@dataclass(frozen=True, slots=True)
class DeepSeekProvider:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = 30.0

    @classmethod
    def from_environment(cls) -> DeepSeekProvider:
        api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not api_key:
            raise LLMConfigurationError("DEEPSEEK_API_KEY is not set. Export it before running an LLM demo.")
        base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
        if not base_url:
            raise LLMConfigurationError("DEEPSEEK_BASE_URL must not be empty.")
        model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash").strip()
        if not model:
            raise LLMConfigurationError("DEEPSEEK_MODEL must not be empty.")
        timeout_text = os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", "30").strip()
        try:
            timeout_seconds = float(timeout_text)
        except ValueError as error:
            raise LLMConfigurationError("DEEPSEEK_TIMEOUT_SECONDS must be a number.") from error
        if timeout_seconds <= 0:
            raise LLMConfigurationError("DEEPSEEK_TIMEOUT_SECONDS must be positive.")
        return cls(
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
        )

    def generate_structured(self, *, prompt: str, schema: Mapping[str, object]) -> str:
        del schema  # DeepSeek JSON Output accepts json_object rather than arbitrary JSON Schema.
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return valid JSON only. Follow the requested JSON object shape exactly."},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
            "max_tokens": 300,
            "stream": False,
        }
        request = Request(
            f"{self.base_url}/chat/completions",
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
            if 500 <= error.code < 600:
                raise LLMProviderTransientError(
                    f"DeepSeek request temporarily failed with HTTP {error.code}."
                ) from error
            raise LLMProviderError(f"DeepSeek request failed with HTTP {error.code}.") from error
        except (TimeoutError, socket.timeout) as error:
            raise LLMProviderTransientError("DeepSeek request timed out.") from error
        except (ConnectionError, URLError) as error:
            raise LLMProviderTransientError(
                "DeepSeek request temporarily failed: network error."
            ) from error

        try:
            response_payload = json.loads(raw_payload)
        except json.JSONDecodeError as error:
            raise LLMProviderError("DeepSeek returned invalid JSON.") from error
        return _extract_content(response_payload)


def _extract_content(payload: object) -> str:
    if not isinstance(payload, Mapping):
        raise LLMProviderError("DeepSeek response must be a JSON object.")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMProviderError("DeepSeek response does not contain choices.")
    first_choice = choices[0]
    if not isinstance(first_choice, Mapping):
        raise LLMProviderError("DeepSeek response choice must be a JSON object.")
    message = first_choice.get("message")
    if not isinstance(message, Mapping):
        raise LLMProviderError("DeepSeek response does not contain a message.")
    content = message.get("content")
    if not isinstance(content, str) or not content:
        raise LLMProviderError("DeepSeek response does not contain message content.")
    return content
