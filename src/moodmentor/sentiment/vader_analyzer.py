"""NLTK VADER baseline sentiment analyzer."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from pydantic import BaseModel

from moodmentor.exceptions import PreprocessingError

SentimentLabel = Literal["positive", "negative", "neutral"]


class VaderScores(BaseModel):
    """Raw VADER polarity score breakdown."""

    positive: float
    negative: float
    neutral: float
    compound: float


class VaderResult(BaseModel):
    """Structured VADER sentiment classification output."""

    sentiment: SentimentLabel
    scores: VaderScores


@lru_cache(maxsize=1)
def get_vader_analyzer() -> SentimentIntensityAnalyzer:
    """Load and cache NLTK VADER SentimentIntensityAnalyzer."""
    try:
        nltk.data.find("sentiment/vader_lexicon.zip")
    except LookupError:
        try:
            nltk.data.find("sentiment/vader_lexicon")
        except LookupError as exc:
            raise PreprocessingError(
                "NLTK VADER lexicon is missing. "
                "Run: python -c \"import nltk; nltk.download('vader_lexicon')\"",
                code="nltk_resource_missing",
            ) from exc
    return SentimentIntensityAnalyzer()


def classify_vader_compound(compound: float) -> SentimentLabel:
    """Apply standard VADER compound thresholds (>= 0.05 positive, <= -0.05 negative)."""
    if compound >= 0.05:
        return "positive"
    if compound <= -0.05:
        return "negative"
    return "neutral"


def analyze_vader_sentiment(text: str) -> VaderResult:
    """Compute VADER sentiment scores on raw/cleaned text preserving punctuation and casing."""
    analyzer = get_vader_analyzer()
    raw_scores = analyzer.polarity_scores(text)
    compound = round(float(raw_scores["compound"]), 4)
    label = classify_vader_compound(compound)
    return VaderResult(
        sentiment=label,
        scores=VaderScores(
            positive=round(float(raw_scores["pos"]), 4),
            negative=round(float(raw_scores["neg"]), 4),
            neutral=round(float(raw_scores["neu"]), 4),
            compound=compound,
        ),
    )

