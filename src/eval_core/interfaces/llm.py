from collections.abc import Mapping
from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Returns JSON text that conforms to a caller-supplied schema."""

    def generate_structured(self, *, prompt: str, schema: Mapping[str, object]) -> str:
        """Generate one structured JSON response without exposing provider details."""
