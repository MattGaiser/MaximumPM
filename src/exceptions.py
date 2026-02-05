"""Custom exceptions for Claude Meetings."""

from __future__ import annotations


class MeetingsError(Exception):
    """Base exception for Claude Meetings."""

    pass


class ConfigurationError(MeetingsError):
    """Configuration-related errors."""

    pass


class APIKeyMissingError(ConfigurationError):
    """API key is missing or invalid."""

    def __init__(self, key_name: str):
        self.key_name = key_name
        super().__init__(
            f"{key_name} is not configured. Run `/meetings setup` to configure it."
        )


class RecallAPIError(MeetingsError):
    """Errors from Recall.ai API."""

    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)


class TranscriptNotAvailableError(RecallAPIError):
    """Transcript is not yet available."""

    def __init__(self, bot_id: str):
        self.bot_id = bot_id
        super().__init__(
            f"Transcript not available for meeting {bot_id}. "
            "The meeting may still be in progress or processing."
        )


class EmbeddingError(MeetingsError):
    """Errors during embedding generation."""

    pass


class VectorStoreError(MeetingsError):
    """Errors with vector store operations."""

    pass


class SearchError(MeetingsError):
    """Errors during search operations."""

    pass


class SyncError(MeetingsError):
    """Errors during meeting sync."""

    pass
