"""Provider-specific completed-conversation adapters."""

from eval_ingestion.providers.callo import CalloConversationAdapter
from eval_ingestion.providers.vapi import VapiConversationAdapter

__all__ = ["CalloConversationAdapter", "VapiConversationAdapter"]
