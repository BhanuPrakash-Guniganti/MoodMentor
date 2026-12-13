"""Direct text ingestion for journal entries, emails, chat messages, and API inputs."""

from __future__ import annotations

from typing import Any, Literal

from moodmentor.ingestion.validation import (
    IngestedEntry,
    generate_entry_id,
    validate_raw_text,
)


def ingest_text(
    text: str | None,
    *,
    source_type: Literal["text", "txt", "csv", "api"] = "text",
    max_length: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> IngestedEntry:
    """Validate and wrap raw text into an IngestedEntry with a stable unique ID."""
    validated = validate_raw_text(text, max_length=max_length)
    entry_id = generate_entry_id(validated, source_type=source_type)
    return IngestedEntry(
        entry_id=entry_id,
        text=validated,
        source_type=source_type,
        row_index=None,
        metadata=metadata or {},
    )

