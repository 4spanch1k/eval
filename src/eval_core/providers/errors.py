"""Provider-independent failures exposed by LLM adapters."""


class LLMConfigurationError(RuntimeError):
    """Raised before a provider call when local configuration is incomplete."""


class LLMProviderError(RuntimeError):
    """Raised when a provider cannot supply a usable structured response."""


class LLMProviderTransientError(LLMProviderError):
    """Raised for temporary transport or provider failures that may be retried."""
