"""Baseline sentiment analysis package."""

from moodmentor.sentiment.sentiment_service import (
    InitialSentimentReport,
    analyze_entry_sentiment,
    analyze_text_sentiment,
)
from moodmentor.sentiment.vader_analyzer import (
    SentimentLabel,
    VaderResult,
    VaderScores,
    analyze_vader_sentiment,
    classify_vader_compound,
)

__all__ = [
    "InitialSentimentReport",
    "SentimentLabel",
    "VaderResult",
    "VaderScores",
    "analyze_entry_sentiment",
    "analyze_text_sentiment",
    "analyze_vader_sentiment",
    "classify_vader_compound",
]

