"""Custom exception hierarchy for MoodMentor."""

from __future__ import annotations


class MoodMentorError(Exception):
    """Base exception for all domain errors in MoodMentor."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "moodmentor_error",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ValidationError(MoodMentorError):
    """Raised when user-supplied text or parameters fail validation."""

    def __init__(self, message: str, *, code: str = "validation_error") -> None:
        super().__init__(message, code=code, status_code=422)


class EmptyInputError(ValidationError):
    """Raised when text input is empty or whitespace-only."""

    def __init__(self, message: str = "Input text cannot be empty or whitespace-only.") -> None:
        super().__init__(message, code="empty_input")


class UnsupportedFileError(ValidationError):
    """Raised when an uploaded file has an unsupported extension or format."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="unsupported_file")


class FileSizeLimitError(ValidationError):
    """Raised when an uploaded file exceeds the configured byte limit."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="file_too_large")


class EncodingError(ValidationError):
    """Raised when a file cannot be decoded cleanly as UTF-8."""

    def __init__(
        self,
        message: str = "File encoding is invalid or unsupported. Please save the file as UTF-8.",
    ) -> None:
        super().__init__(message, code="invalid_encoding")


class CSVFormatError(ValidationError):
    """Raised when a CSV file is malformed or missing the requested text column."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="invalid_csv")


class PreprocessingError(MoodMentorError):
    """Raised when NLP preprocessing encounters an unexpected failure."""

    def __init__(self, message: str, *, code: str = "preprocessing_error") -> None:
        super().__init__(message, code=code, status_code=500)


class SpacyModelMissingError(PreprocessingError):
    """Raised when the configured spaCy language model is not installed."""

    def __init__(self, model_name: str) -> None:
        super().__init__(
            f"spaCy language model '{model_name}' is not installed. "
            f"Install it with: python -m spacy download {model_name}",
            code="spacy_model_missing",
        )


class ModelUnavailableError(MoodMentorError):
    """Raised when an emotion classification model cannot be loaded."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="model_unavailable", status_code=503)


class AuthenticationError(MoodMentorError):
    """Raised when authentication fails due to invalid credentials or token."""

    def __init__(self, message: str = "Invalid authentication credentials.") -> None:
        super().__init__(message, code="authentication_error", status_code=401)


class AuthorizationError(MoodMentorError):
    """Raised when an authenticated user attempts unauthorized access."""

    def __init__(self, message: str = "You are not authorized to access this resource.") -> None:
        super().__init__(message, code="authorization_error", status_code=403)


class NotFoundError(MoodMentorError):
    """Raised when a requested record does not exist."""

    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message, code="not_found", status_code=404)


class ConflictError(MoodMentorError):
    """Raised when creating a duplicate resource such as an already-registered email."""

    def __init__(self, message: str = "Resource conflict.") -> None:
        super().__init__(message, code="conflict", status_code=409)


class RateLimitExceededError(MoodMentorError):
    """Raised when a client exceeds the configured API request rate limit."""

    def __init__(self, message: str = "Rate limit exceeded. Please try again shortly.") -> None:
        super().__init__(message, code="rate_limit_exceeded", status_code=429)


class DatabaseUnavailableError(MoodMentorError):
    """Raised when PostgreSQL cannot be reached or fails during a transaction."""

    def __init__(self, message: str = "Database service is currently unavailable.") -> None:
        super().__init__(message, code="database_unavailable", status_code=503)

