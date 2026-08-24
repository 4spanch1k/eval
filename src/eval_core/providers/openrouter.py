"""OpenRouter chat-completions adapter using only the Python standard library."""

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
class OpenRouterProvider:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = 30.0
    max_tokens: int = 300

    @classmethod
    def from_environment(cls, *, model: str | None = None) -> OpenRouterProvider:
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise LLMConfigurationError(
                "OPENROUTER_API_KEY is not set. Export it before running an OpenRouter command."
            )
        base_url = os.environ.get(
            "OPENROUTER_BASE_URL",
            "https://openrouter.ai/api/v1",
        ).strip().rstrip("/")
        if not base_url:
            raise LLMConfigurationError("OPENROUTER_BASE_URL must not be empty.")
        configured_model = model if model is not None else os.environ.get("OPENROUTER_MODEL", "")
        configured_model = configured_model.strip()
        if not configured_model:
            raise LLMConfigurationError(
                "OPENROUTER_MODEL is not set. Configure the exact OpenRouter model slug."
            )
        timeout_text = os.environ.get("OPENROUTER_TIMEOUT_SECONDS", "30").strip()
        try:
            timeout_seconds = float(timeout_text)
        except ValueError as error:
            raise LLMConfigurationError("OPENROUTER_TIMEOUT_SECONDS must be a number.") from error
        if timeout_seconds <= 0:
            raise LLMConfigurationError("OPENROUTER_TIMEOUT_SECONDS must be positive.")
        max_tokens_text = os.environ.get("OPENROUTER_MAX_TOKENS")
        if max_tokens_text is None:
            max_tokens = 300
        else:
            try:
                max_tokens = int(max_tokens_text.strip())
            except ValueError as error:
                raise LLMConfigurationError(
                    "OPENROUTER_MAX_TOKENS must be an integer."
                ) from error
            if max_tokens <= 0:
                raise LLMConfigurationError(
                    "OPENROUTER_MAX_TOKENS must be positive."
                )
        return cls(
            api_key=api_key,
            base_url=base_url,
            model=configured_model,
            timeout_seconds=timeout_seconds,
            max_tokens=max_tokens,
        )

    def generate_structured(self, *, prompt: str, schema: Mapping[str, object]) -> str:
        response = self._request(prompt=prompt, schema=schema)
        return _extract_content(_decode_response_payload(response.raw_payload))

    def diagnose_structured(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> OpenRouterResponseDiagnostics:
        """Return response metadata without exposing prompt, content, or reasoning."""

        response = self._request(prompt=prompt, schema=schema)
        try:
            response_payload = json.loads(response.raw_payload)
        except json.JSONDecodeError:
            return _diagnose_response(
                payload=None,
                http_status=response.http_status,
                response_json_valid=False,
                request_max_tokens=self.max_tokens,
            )
        return _diagnose_response(
            payload=response_payload,
            http_status=response.http_status,
            response_json_valid=True,
            request_max_tokens=self.max_tokens,
        )

    def _request(
        self,
        *,
        prompt: str,
        schema: Mapping[str, object],
    ) -> _OpenRouterResponse:
        del schema  # OpenRouter-compatible models use the existing JSON object contract.
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return valid JSON only. Follow the requested JSON object shape exactly."},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": self.max_tokens,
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
                http_status = _response_status(response)
        except HTTPError as error:
            if error.code == 429:
                raise OpenRouterRateLimitError(
                    metadata=_rate_limit_metadata(error.headers)
                ) from error
            if 500 <= error.code < 600:
                raise LLMProviderTransientError(
                    f"OpenRouter request temporarily failed with HTTP {error.code}."
                ) from error
            raise LLMProviderError(
                f"OpenRouter request failed with HTTP {error.code}."
            ) from error
        except (TimeoutError, socket.timeout) as error:
            raise LLMProviderTransientError("OpenRouter request timed out.") from error
        except (ConnectionError, URLError) as error:
            raise LLMProviderTransientError(
                "OpenRouter request temporarily failed: network error."
            ) from error
        return _OpenRouterResponse(raw_payload=raw_payload, http_status=http_status)


@dataclass(frozen=True, slots=True)
class _OpenRouterResponse:
    raw_payload: str
    http_status: int | None


@dataclass(frozen=True, slots=True)
class OpenRouterRateLimitMetadata:
    """Whitelisted response headers safe to expose in diagnostics."""

    retry_after: str | None
    limit: str | None
    remaining: str | None
    reset: str | None


class OpenRouterRateLimitError(LLMProviderTransientError):
    """HTTP 429 with safe rate-limit metadata and no response body."""

    def __init__(self, *, metadata: OpenRouterRateLimitMetadata) -> None:
        self.http_status = 429
        self.metadata = metadata
        super().__init__("OpenRouter request temporarily failed with HTTP 429.")


@dataclass(frozen=True, slots=True)
class OpenRouterResponseDiagnostics:
    """Safe response metadata; it intentionally contains no response text."""

    http_status: int | None
    response_json_valid: bool
    response_model: str | None
    choices_count: int | None
    finish_reason: str
    message_keys: tuple[str, ...] | None
    content_status: str
    content_type: str
    content_char_length: int | None
    reasoning_present: bool
    reasoning_details_present: bool
    tool_calls_present: bool
    refusal_present: bool
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    reasoning_tokens: int | None
    request_max_tokens: int | None
    request_max_completion_tokens: int | None
    reasoning_config_explicit: bool


def _rate_limit_metadata(headers: object) -> OpenRouterRateLimitMetadata:
    return OpenRouterRateLimitMetadata(
        retry_after=_safe_header_value(headers, "Retry-After"),
        limit=_safe_header_value(
            headers,
            "X-RateLimit-Limit",
            "RateLimit-Limit",
            "X-RateLimit-Requests-Limit",
        ),
        remaining=_safe_header_value(
            headers,
            "X-RateLimit-Remaining",
            "RateLimit-Remaining",
            "X-RateLimit-Requests-Remaining",
        ),
        reset=_safe_header_value(
            headers,
            "X-RateLimit-Reset",
            "RateLimit-Reset",
            "X-RateLimit-Requests-Reset",
            "X-RateLimit-Reset-Requests",
        ),
    )


def _safe_header_value(headers: object, *names: str) -> str | None:
    getter = getattr(headers, "get", None)
    if not callable(getter):
        return None
    for name in names:
        value = getter(name)
        if value is None:
            continue
        text = str(value).strip()
        if text and len(text) <= 256 and "\r" not in text and "\n" not in text:
            return text
    return None


def _decode_response_payload(raw_payload: str) -> object:
    try:
        return json.loads(raw_payload)
    except json.JSONDecodeError as error:
        raise LLMProviderError("OpenRouter returned invalid JSON.") from error


def _response_status(response: object) -> int | None:
    status = getattr(response, "status", None)
    if status is None:
        getcode = getattr(response, "getcode", None)
        status = getcode() if callable(getcode) else None
    if isinstance(status, int) and not isinstance(status, bool):
        return status
    return None


def _diagnose_response(
    *,
    payload: object | None,
    http_status: int | None,
    response_json_valid: bool,
    request_max_tokens: int,
) -> OpenRouterResponseDiagnostics:
    if not response_json_valid or not isinstance(payload, Mapping):
        return OpenRouterResponseDiagnostics(
            http_status=http_status,
            response_json_valid=response_json_valid,
            response_model=None,
            choices_count=None,
            finish_reason="unavailable",
            message_keys=None,
            content_status="unavailable",
            content_type="unavailable",
            content_char_length=None,
            reasoning_present=False,
            reasoning_details_present=False,
            tool_calls_present=False,
            refusal_present=False,
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
            reasoning_tokens=None,
            request_max_tokens=request_max_tokens,
            request_max_completion_tokens=None,
            reasoning_config_explicit=False,
        )

    choices = payload.get("choices")
    choices_count = len(choices) if isinstance(choices, list) else None
    first_choice = choices[0] if isinstance(choices, list) and choices else None
    if isinstance(first_choice, Mapping):
        finish_reason = _safe_metadata_text(
            first_choice.get("finish_reason"),
            missing="missing",
        )
        message = first_choice.get("message")
    else:
        finish_reason = "unavailable"
        message = None

    if isinstance(message, Mapping):
        message_keys = tuple(sorted(str(key) for key in message.keys()))
        content = message.get("content")
        content_status, content_type, content_char_length = _content_metadata(content)
        reasoning_present = "reasoning" in message
        reasoning_details_present = "reasoning_details" in message
        tool_calls_present = "tool_calls" in message
        refusal_present = "refusal" in message
    else:
        message_keys = None
        content_status = "missing"
        content_type = "missing"
        content_char_length = None
        reasoning_present = False
        reasoning_details_present = False
        tool_calls_present = False
        refusal_present = False

    usage = payload.get("usage")
    response_model = payload.get("model")
    return OpenRouterResponseDiagnostics(
        http_status=http_status,
        response_json_valid=True,
        response_model=response_model if isinstance(response_model, str) else None,
        choices_count=choices_count,
        finish_reason=finish_reason,
        message_keys=message_keys,
        content_status=content_status,
        content_type=content_type,
        content_char_length=content_char_length,
        reasoning_present=reasoning_present,
        reasoning_details_present=reasoning_details_present,
        tool_calls_present=tool_calls_present,
        refusal_present=refusal_present,
        prompt_tokens=_usage_token(usage, "prompt_tokens"),
        completion_tokens=_usage_token(usage, "completion_tokens"),
        total_tokens=_usage_token(usage, "total_tokens"),
        reasoning_tokens=_reasoning_tokens(usage),
        request_max_tokens=request_max_tokens,
        request_max_completion_tokens=None,
        reasoning_config_explicit=False,
    )


def _content_metadata(content: object) -> tuple[str, str, int | None]:
    if content is None:
        return "null", "null", None
    if isinstance(content, str):
        if not content:
            return "empty", "str", None
        return "non-empty", "str", len(content)
    return "non-empty", type(content).__name__, None


def _safe_metadata_text(value: object, *, missing: str) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return value if value else "empty"
    return type(value).__name__ if value is not None else missing


def _usage_token(usage: object, key: str) -> int | None:
    if not isinstance(usage, Mapping):
        return None
    value = usage.get(key)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _reasoning_tokens(usage: object) -> int | None:
    if not isinstance(usage, Mapping):
        return None
    candidates: list[object] = [usage.get("reasoning_tokens")]
    for details_key in (
        "completion_tokens_details",
        "reasoning_tokens_details",
        "output_tokens_details",
    ):
        details = usage.get(details_key)
        if isinstance(details, Mapping):
            candidates.append(details.get("reasoning_tokens"))
    for value in candidates:
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
    return None


def _extract_content(payload: object) -> str:
    if not isinstance(payload, Mapping):
        raise LLMProviderError("OpenRouter response must be a JSON object.")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMProviderError("OpenRouter response does not contain choices.")
    first_choice = choices[0]
    if not isinstance(first_choice, Mapping):
        raise LLMProviderError("OpenRouter response choice must be a JSON object.")
    message = first_choice.get("message")
    if not isinstance(message, Mapping):
        raise LLMProviderError("OpenRouter response does not contain a message.")
    content = message.get("content")
    if not isinstance(content, str) or not content:
        raise LLMProviderError("OpenRouter response does not contain message content.")
    return content
