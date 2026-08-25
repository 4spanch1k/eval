"""Minimal server-side HTTP client for fetching one existing Vapi call."""

from __future__ import annotations

import json
import math
import os
import socket
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


VAPI_DEFAULT_BASE_URL = "https://api.vapi.ai"
VAPI_DEFAULT_TIMEOUT_SECONDS = 10.0


class VapiClientError(RuntimeError):
    """Base class for safe failures at the Vapi HTTP boundary."""


class VapiConfigurationError(VapiClientError):
    """Required server-side Vapi configuration is missing or invalid."""


class VapiInvalidCallIdError(VapiClientError):
    """A caller supplied an unusable Vapi call identifier."""


class VapiAuthenticationError(VapiClientError):
    """Vapi rejected the configured private credentials."""


class VapiCallNotFoundError(VapiClientError):
    """Vapi has no call available for the supplied identifier."""


class VapiRateLimitError(VapiClientError):
    """Vapi temporarily rejected the request because of rate limiting."""


class VapiUpstreamError(VapiClientError):
    """Vapi returned an unavailable or unexpected HTTP response."""


class VapiConnectivityError(VapiClientError):
    """The server could not reach Vapi within the configured timeout."""


class VapiResponseError(VapiClientError):
    """Vapi returned a body that is not a supported JSON object."""


@runtime_checkable
class VapiCallClient(Protocol):
    def get_call(self, call_id: str) -> Mapping[str, object]:
        """Fetch one existing Vapi call as a raw JSON object."""


class _HttpResponse(Protocol):
    status: int

    def read(self) -> bytes: ...

    def __enter__(self) -> _HttpResponse: ...

    def __exit__(
        self,
        exc_type: object,
        exc_value: object,
        traceback: object,
    ) -> None: ...


HttpOpen = Callable[..., _HttpResponse]


def _require_call_id(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VapiInvalidCallIdError("Vapi call ID must be a non-empty string")
    normalized = value.strip()
    if any(ord(character) < 32 for character in normalized):
        raise VapiInvalidCallIdError("Vapi call ID contains unsupported characters")
    return normalized


def _raise_for_status(status: int) -> None:
    if status in {401, 403}:
        raise VapiAuthenticationError("Vapi rejected the configured server credentials")
    if status == 404:
        raise VapiCallNotFoundError("The requested Vapi call was not found")
    if status == 429:
        raise VapiRateLimitError("Vapi temporarily rate-limited the request")
    if status >= 500:
        raise VapiUpstreamError("Vapi is temporarily unavailable")
    if status >= 400:
        raise VapiUpstreamError("Vapi rejected the call fetch request")


@dataclass(frozen=True, slots=True)
class VapiHttpCallClient:
    """Fetch completed-call data without adding the Vapi SDK or retries."""

    api_key: str = field(repr=False)
    base_url: str = VAPI_DEFAULT_BASE_URL
    timeout_seconds: float = VAPI_DEFAULT_TIMEOUT_SECONDS
    opener: HttpOpen = field(default=urlopen, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.api_key, str) or not self.api_key.strip():
            raise VapiConfigurationError("VAPI_API_KEY is not configured")
        if not isinstance(self.base_url, str) or not self.base_url.strip():
            raise VapiConfigurationError("Vapi base URL is invalid")
        if (
            not isinstance(self.timeout_seconds, (int, float))
            or isinstance(self.timeout_seconds, bool)
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
        ):
            raise VapiConfigurationError("Vapi timeout must be a positive finite number")
        object.__setattr__(self, "api_key", self.api_key.strip())
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))
        object.__setattr__(self, "timeout_seconds", float(self.timeout_seconds))

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        opener: HttpOpen | None = None,
    ) -> VapiHttpCallClient:
        source = os.environ if environ is None else environ
        api_key = source.get("VAPI_API_KEY", "")
        if not api_key.strip():
            raise VapiConfigurationError("VAPI_API_KEY is not configured")
        return cls(api_key=api_key, opener=urlopen if opener is None else opener)

    def get_call(self, call_id: str) -> Mapping[str, object]:
        normalized_call_id = _require_call_id(call_id)
        url = f"{self.base_url}/call/{quote(normalized_call_id, safe='')}"
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                _raise_for_status(response.status)
                body = response.read()
        except HTTPError as error:
            try:
                _raise_for_status(error.code)
            finally:
                error.close()
            raise VapiUpstreamError("Vapi rejected the call fetch request") from None
        except (TimeoutError, socket.timeout, ConnectionError, URLError, OSError):
            raise VapiConnectivityError(
                "The Eval server could not reach Vapi"
            ) from None

        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise VapiResponseError("Vapi returned an invalid JSON response") from None
        if not isinstance(parsed, dict):
            raise VapiResponseError("Vapi returned a non-object JSON response")
        return parsed
