"""Milestone 1 tests: text/file ingestion, NLP preprocessing, and VADER sentiment."""

from __future__ import annotations

import pytest

from moodmentor.exceptions import (
    CSVFormatError,
    EmptyInputError,
    EncodingError,
    FileSizeLimitError,
    SpacyModelMissingError,
    UnsupportedFileError,
    ValidationError,
)
from moodmentor.ingestion import ingest_csv_bytes, ingest_text, ingest_txt_bytes
from moodmentor.preprocessing import PreprocessingConfig, preprocess_text
from moodmentor.sentiment import analyze_text_sentiment, analyze_vader_sentiment


def test_ingest_normal_text_and_stable_id() -> None:
    e1 = ingest_text("  I feel happy and energized today!  ")
    e2 = ingest_text("I feel happy and energized today!")
    assert e1.text == "I feel happy and energized today!"
    assert e1.entry_id == e2.entry_id
    assert e1.source_type == "text"


@pytest.mark.parametrize("bad_input", ["", "   ", "\n\t  ", None])
def test_ingest_empty_and_whitespace_rejected(bad_input) -> None:
    with pytest.raises(EmptyInputError):
        ingest_text(bad_input)


def test_ingest_very_short_text_allowed() -> None:
    entry = ingest_text("Ok.")
    assert entry.text == "Ok."


def test_ingest_overly_long_text_rejected() -> None:
    with pytest.raises(ValidationError):
        ingest_text("a" * 200, max_length=100)


def test_preprocessing_preserves_original_punctuation_and_negation() -> None:
    raw = "I am NOT happy about this!!   Why didn't it work?"
    result = preprocess_text(raw)
    assert result.original_text == raw
    assert "NOT" in result.cleaned_text
    assert "!!" in result.cleaned_text
    assert "not" in result.lemmas or "n't" in result.filtered_tokens
    assert result.status == "success"
    assert len(result.tokens) >= len(result.filtered_tokens) > 0


def test_preprocessing_missing_spacy_model_error() -> None:
    cfg = PreprocessingConfig(spacy_model="nonexistent_spacy_model_xyz")
    with pytest.raises(SpacyModelMissingError):
        preprocess_text("Testing missing spaCy language model.", config=cfg)


def test_vader_positive_negative_neutral_and_mixed() -> None:
    pos = analyze_vader_sentiment("I am thrilled, grateful, and genuinely happy today!")
    assert pos.sentiment == "positive"
    assert pos.scores.compound >= 0.05

    neg = analyze_vader_sentiment("I feel terrible, hopeless, and completely exhausted.")
    assert neg.sentiment == "negative"
    assert neg.scores.compound <= -0.05

    neu = analyze_vader_sentiment("The notebook is on the wooden desk beside the lamp.")
    assert neu.sentiment == "neutral"
    assert -0.05 < neu.scores.compound < 0.05

    mixed = analyze_text_sentiment(
        "I am excited about the opportunity, though really stressed about the deadline."
    )
    assert mixed.sentiment_label in {"positive", "negative", "neutral"}
    assert mixed.processing_status == "success"
    assert mixed.entry_id


def test_txt_upload_valid_and_invalid() -> None:
    content = b"First journal line.\n\nSecond happier line!\n"
    batch = ingest_txt_bytes(content, "journal.txt", split_lines=True)
    assert batch.valid_count == 2
    assert batch.skipped_count == 1
    assert len({e.entry_id for e in batch.entries}) == 2

    with pytest.raises(UnsupportedFileError):
        ingest_txt_bytes(b"hello", "notes.pdf")

    with pytest.raises(EncodingError):
        ingest_txt_bytes(b"\xff\xfe\x00\x80invalid", "bad.txt")

    with pytest.raises(FileSizeLimitError):
        ingest_txt_bytes(b"a" * 500, "big.txt", max_bytes=100)


def test_csv_upload_multiple_rows_skipped_rows_and_errors() -> None:
    csv_bytes = (
        b"id,text,note\n"
        b"1,\"I feel grateful today.\",ok\n"
        b"2,\"   \",empty\n"
        b"3,\"Stressed about deadlines.\",ok\n"
    )
    batch = ingest_csv_bytes(csv_bytes, "entries.csv", text_column="text")
    assert batch.total_rows == 3
    assert batch.valid_count == 2
    assert batch.skipped_count == 1
    assert batch.skipped_rows[0]["row_number"] == 3

    # Missing required text column
    bad_col_csv = b"id,body\n1,Hello world\n"
    with pytest.raises(CSVFormatError) as exc_info:
        ingest_csv_bytes(bad_col_csv, "missing_col.csv", text_column="text")
    assert "body" in exc_info.value.message

    # Custom text column supported
    custom_batch = ingest_csv_bytes(bad_col_csv, "custom.csv", text_column="body")
    assert custom_batch.valid_count == 1

    # Invalid encoding
    with pytest.raises(EncodingError):
        ingest_csv_bytes(b"\xff\xfe\xfa\xfb", "bad_enc.csv")

    # Unsupported extension
    with pytest.raises(UnsupportedFileError):
        ingest_csv_bytes(csv_bytes, "entries.xlsx")

