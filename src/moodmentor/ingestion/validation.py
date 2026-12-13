"""Validation helpers and structured models for MoodMentor text ingestion."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from moodmentor.config import get_settings
from moodmentor.exceptions import (
    EmptyInputError,
    EncodingError,
    FileSizeLimitError,
    ValidationError,
)

_ENTRY_ID_NAMESPACE = uuid.UUID("7f3d589c-8b1e-4b3b-8a6b-9f9a2b4c1d2e")


class IngestedEntry(BaseModel):
    """Represents a single validated text entry ready for NLP processing."""

    entry_id: str
    text: str
    source_type: Literal["text", "txt", "csv", "api"] = "text"
    row_index: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestionBatchResult(BaseModel):
    """Result of ingesting a file or batch of entries, including skipped rows."""

    entries: list[IngestedEntry] = Field(default_factory=list)
    skipped_rows: list[dict[str, Any]] = Field(default_factory=list)
    total_rows: int = 0
    valid_count: int = 0
    skipped_count: int = 0
    warnings: list[str] = Field(default_factory=list)


def generate_entry_id(
    text: str,
    source_type: str = "text",
    row_index: int | None = None,
) -> str:
    """Generate a stable, deterministic UUIDv5 identifier for an ingested text entry."""
    key = f"{source_type}:{row_index if row_index is not None else 'single'}:{text}"
    return str(uuid.uuid5(_ENTRY_ID_NAMESPACE, key))


def validate_raw_text(text: str | None, max_length: int | None = None) -> str:
    """Validate that input text is a non-empty string within the configured length limit.

    Preserves internal punctuation, casing, and negation while trimming outer whitespace.
    """
    if text is None or not isinstance(text, str):
        raise EmptyInputError("Input text must be a non-empty string.")

    stripped = text.strip()
    if not stripped:
        raise EmptyInputError()

    limit = max_length if max_length is not None else get_settings().max_text_length
    if len(stripped) > limit:
        raise ValidationError(
            f"Input text exceeds maximum allowed length of {limit} characters "
            f"(received {len(stripped)})."
        )
    return stripped


def validate_file_size(size_bytes: int, max_bytes: int | None = None) -> None:
    """Ensure uploaded content is non-empty and within the configured byte limit."""
    if size_bytes <= 0:
        raise EmptyInputError("Uploaded file is empty.")

    limit = max_bytes if max_bytes is not None else get_settings().max_upload_size_bytes
    if size_bytes > limit:
        raise FileSizeLimitError(
            f"Uploaded file size ({size_bytes} bytes) exceeds limit ({limit} bytes)."
        )


def decode_utf8_bytes(raw_bytes: bytes) -> str:
    """Decode raw uploaded bytes strictly as UTF-8 (with optional BOM)."""
    if not raw_bytes:
        raise EmptyInputError("Uploaded file is empty.")
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise EncodingError(
            "Unable to decode file as UTF-8. Please ensure the file is valid UTF-8 text."
        ) from exc

