"""TXT and CSV file ingestion with validation, error reporting, and batch support."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from moodmentor.exceptions import (
    CSVFormatError,
    EmptyInputError,
    UnsupportedFileError,
    ValidationError,
)
from moodmentor.ingestion.validation import (
    IngestedEntry,
    IngestionBatchResult,
    decode_utf8_bytes,
    generate_entry_id,
    validate_file_size,
    validate_raw_text,
)


def _check_extension(filename: str, expected_ext: str) -> None:
    ext = Path(filename or "").suffix.lower()
    if ext != expected_ext:
        raise UnsupportedFileError(
            f"Unsupported file extension '{ext or 'none'}'. Expected '{expected_ext}'."
        )


def ingest_txt_bytes(
    content: bytes,
    filename: str = "upload.txt",
    *,
    split_lines: bool = True,
    max_bytes: int | None = None,
    max_length: int | None = None,
) -> IngestionBatchResult:
    """Parse and validate a UTF-8 TXT file into one or more IngestedEntry records."""
    _check_extension(filename, ".txt")
    validate_file_size(len(content), max_bytes=max_bytes)
    decoded = decode_utf8_bytes(content)

    if not decoded.strip():
        raise EmptyInputError("Uploaded TXT file contains no readable text.")

    entries: list[IngestedEntry] = []
    skipped_rows: list[dict] = []
    warnings: list[str] = []

    if not split_lines:
        validated = validate_raw_text(decoded, max_length=max_length)
        entries.append(
            IngestedEntry(
                entry_id=generate_entry_id(validated, source_type="txt", row_index=1),
                text=validated,
                source_type="txt",
                row_index=1,
                metadata={"filename": Path(filename).name},
            )
        )
        return IngestionBatchResult(
            entries=entries,
            skipped_rows=[],
            total_rows=1,
            valid_count=1,
            skipped_count=0,
        )

    raw_lines = decoded.splitlines()
    for idx, line in enumerate(raw_lines, start=1):
        try:
            validated = validate_raw_text(line, max_length=max_length)
            entries.append(
                IngestedEntry(
                    entry_id=generate_entry_id(validated, source_type="txt", row_index=idx),
                    text=validated,
                    source_type="txt",
                    row_index=idx,
                    metadata={"filename": Path(filename).name},
                )
            )
        except ValidationError as exc:
            skipped_rows.append({"row_number": idx, "reason": exc.message})

    if not entries:
        raise EmptyInputError("No valid non-empty lines found in TXT file.")

    if skipped_rows:
        warnings.append(f"Skipped {len(skipped_rows)} empty or invalid line(s) in {filename}.")

    return IngestionBatchResult(
        entries=entries,
        skipped_rows=skipped_rows,
        total_rows=len(raw_lines),
        valid_count=len(entries),
        skipped_count=len(skipped_rows),
        warnings=warnings,
    )


def inspect_csv_columns(content: bytes, filename: str = "upload.csv", max_bytes: int | None = None) -> list[str]:
    """Return column headers from a CSV file for UI column selection."""
    _check_extension(filename, ".csv")
    validate_file_size(len(content), max_bytes=max_bytes)
    decoded = decode_utf8_bytes(content)
    reader = csv.reader(io.StringIO(decoded))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise CSVFormatError("CSV file is empty and contains no header row.") from exc
    columns = [col.strip() for col in header if col is not None]
    if not columns or all(col == "" for col in columns):
        raise CSVFormatError("CSV header row contains no valid column names.")
    return columns


def ingest_csv_bytes(
    content: bytes,
    filename: str = "upload.csv",
    *,
    text_column: str = "text",
    max_bytes: int | None = None,
    max_length: int | None = None,
) -> IngestionBatchResult:
    """Parse and validate a CSV file, extracting entries from `text_column`."""
    _check_extension(filename, ".csv")
    validate_file_size(len(content), max_bytes=max_bytes)
    decoded = decode_utf8_bytes(content)

    if not decoded.strip():
        raise CSVFormatError("CSV file is empty.")

    try:
        reader = csv.DictReader(io.StringIO(decoded))
        fieldnames = reader.fieldnames
    except csv.Error as exc:
        raise CSVFormatError(f"Malformed CSV file: {exc}") from exc

    if not fieldnames:
        raise CSVFormatError("CSV file is missing a header row.")

    cleaned_fieldnames = [name.strip() if name else "" for name in fieldnames]
    if text_column not in cleaned_fieldnames:
        raise CSVFormatError(
            f"Required column '{text_column}' was not found in CSV. "
            f"Available columns: {', '.join(col for col in cleaned_fieldnames if col)}"
        )

    entries: list[IngestedEntry] = []
    skipped_rows: list[dict] = []
    warnings: list[str] = []
    total_rows = 0

    try:
        for row_num, raw_row in enumerate(reader, start=2):
            total_rows += 1
            # Normalize keys in case header had leading/trailing spaces
            row = {(k.strip() if k else ""): v for k, v in raw_row.items()}

            if None in row and row[None]:
                skipped_rows.append(
                    {
                        "row_number": row_num,
                        "reason": "Row has extra unmapped columns (malformed CSV row).",
                    }
                )
                continue

            raw_value = row.get(text_column)
            try:
                validated = validate_raw_text(raw_value, max_length=max_length)
            except ValidationError as exc:
                skipped_rows.append({"row_number": row_num, "reason": exc.message})
                continue

            extra_meta = {
                k: v
                for k, v in row.items()
                if k and k != text_column and v is not None and str(v).strip() != ""
            }
            extra_meta["filename"] = Path(filename).name
            entries.append(
                IngestedEntry(
                    entry_id=generate_entry_id(validated, source_type="csv", row_index=row_num),
                    text=validated,
                    source_type="csv",
                    row_index=row_num,
                    metadata=extra_meta,
                )
            )
    except csv.Error as exc:
        raise CSVFormatError(f"Malformed CSV content while parsing rows: {exc}") from exc

    if total_rows == 0:
        raise CSVFormatError("CSV file contains headers but no data rows.")

    if not entries:
        raise CSVFormatError(
            f"No valid text entries found in column '{text_column}'. "
            f"All {total_rows} row(s) were invalid or empty."
        )

    if skipped_rows:
        warnings.append(
            f"Skipped {len(skipped_rows)} of {total_rows} CSV row(s) due to validation issues."
        )

    return IngestionBatchResult(
        entries=entries,
        skipped_rows=skipped_rows,
        total_rows=total_rows,
        valid_count=len(entries),
        skipped_count=len(skipped_rows),
        warnings=warnings,
    )

