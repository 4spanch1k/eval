"""Controlled ingestion errors that never expose complete provider payloads."""


class IngestionError(ValueError):
    """Base error for rejected external conversation data."""


class InvalidProviderPayloadError(IngestionError):
    """Provider data has an invalid field or structure."""


class MissingExternalIdError(IngestionError):
    """Provider data does not identify the external conversation."""


class MissingTranscriptError(IngestionError):
    """Provider data does not contain a transcript collection."""


class EmptyTranscriptError(IngestionError):
    """Provider data contains no usable public conversation turns."""


class MalformedTurnError(IngestionError):
    """A provider transcript turn has an invalid structure."""


class UnknownSpeakerRoleError(IngestionError):
    """A provider role cannot be normalized without guessing."""


class IncompleteExternalConversationError(IngestionError):
    """The provider payload does not represent a completed call."""
