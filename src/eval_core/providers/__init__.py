"""Concrete provider adapters and provider-independent failures."""

from eval_core.providers.deepseek import DeepSeekProvider
from eval_core.providers.errors import (
    LLMConfigurationError,
    LLMProviderError,
    LLMProviderTransientError,
)
from eval_core.providers.openrouter import (
    OpenRouterProvider,
    OpenRouterRateLimitError,
    OpenRouterRateLimitMetadata,
    OpenRouterResponseDiagnostics,
)

__all__ = [
    "DeepSeekProvider",
    "LLMConfigurationError",
    "LLMProviderError",
    "LLMProviderTransientError",
    "OpenRouterProvider",
    "OpenRouterRateLimitError",
    "OpenRouterRateLimitMetadata",
    "OpenRouterResponseDiagnostics",
]
