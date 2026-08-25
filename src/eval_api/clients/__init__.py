"""Infrastructure clients owned by the Eval API/application boundary."""

from eval_api.clients.vapi import (
    VapiAuthenticationError,
    VapiCallClient,
    VapiCallNotFoundError,
    VapiClientError,
    VapiConfigurationError,
    VapiConnectivityError,
    VapiHttpCallClient,
    VapiInvalidCallIdError,
    VapiRateLimitError,
    VapiResponseError,
    VapiUpstreamError,
)

__all__ = [
    "VapiAuthenticationError",
    "VapiCallClient",
    "VapiCallNotFoundError",
    "VapiClientError",
    "VapiConfigurationError",
    "VapiConnectivityError",
    "VapiHttpCallClient",
    "VapiInvalidCallIdError",
    "VapiRateLimitError",
    "VapiResponseError",
    "VapiUpstreamError",
]
