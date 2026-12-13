"""Milestone 1 sentiment service combining ingestion, preprocessing, and VADER analysis."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from moodmentor.ingestion.text_input import ingest_text
from moodmentor.ingestion.validation import IngestedEntry
from moodmentor.preprocessing import PreprocessingConfig, PreprocessingResult, preprocess_text
from moodmentor.sentiment.vader_analyzer import VaderResult, analyze_vader_sentiment


class InitialSentimentReport(BaseModel):
    """Structured Milestone 1 analysis report for a single text entry."""

    entry_id: str
    analysis_date: datetime
    source_type: Literal["text", "txt", "csv", "api"]
    sentiment_label: Literal["positive", "negative", "neutral"]
    positive_score: float
    negative_score: float
    neutral_score: float
    compound_score: float
    processing_status: str
    preprocessing: PreprocessingResult


def analyze_entry_sentiment(
    entry: IngestedEntry,
    *,
    preprocessing_config: PreprocessingConfig | None = None,
) -> InitialSentimentReport:
    """Run preprocessing + VADER sentiment analysis on a validated IngestedEntry."""
    prep_result = preprocess_text(entry.text, config=preprocessing_config)
    # VADER receives the cleaned (punctuation/casing-preserving) text rather than lemmatized text.
    vader_result: VaderResult = analyze_vader_sentiment(prep_result.cleaned_text)

    return InitialSentimentReport(
        entry_id=entry.entry_id,
        analysis_date=datetime.now(UTC),
        source_type=entry.source_type,
        sentiment_label=vader_result.sentiment,
        positive_score=vader_result.scores.positive,
        negative_score=vader_result.scores.negative,
        neutral_score=vader_result.scores.neutral,
        compound_score=vader_result.scores.compound,
        processing_status=prep_result.status,
        preprocessing=prep_result,
    )


def analyze_text_sentiment(
    text: str,
    *,
    source_type: Literal["text", "txt", "csv", "api"] = "text",
    preprocessing_config: PreprocessingConfig | None = None,
) -> InitialSentimentReport:
    """Convenience helper to ingest raw text and return its InitialSentimentReport."""
    entry = ingest_text(text, source_type=source_type)
    return analyze_entry_sentiment(entry, preprocessing_config=preprocessing_config)

