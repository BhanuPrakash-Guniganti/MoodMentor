"""Lightweight, zero-dependency shared constants for MoodMentor UI and backend."""

from __future__ import annotations

from typing import Literal

RecommendationCategory = Literal[
    "breathing",
    "journaling",
    "mindfulness",
    "short_break",
    "gentle_activity",
    "reflective_writing",
    "positive_activity",
    "social_connection",
    "human_support",
    "general_check_in",
]

# Canonical GoEmotions-Ekman label order used by MoodMentor fine-tuned checkpoints.
EKMAN_LABELS: tuple[str, ...] = (
    "anger",
    "disgust",
    "fear",
    "joy",
    "sadness",
    "surprise",
    "neutral",
)
EKMAN_LABEL_SET: frozenset[str] = frozenset(EKMAN_LABELS)

VALID_ACCOUNT_STATUSES: frozenset[str] = frozenset({"active", "inactive", "suspended"})
VALID_FEEDBACK_STATUSES: frozenset[str] = frozenset(
    {"pending", "under_review", "resolved", "rejected"}
)
VALID_FEEDBACK_CATEGORIES: frozenset[str] = frozenset(
    {
        "incorrect_emotion_detection",
        "irrelevant_recommendation",
        "recommendation_quality",
        "application_bug",
        "file_upload_issue",
        "general_suggestion",
        "other",
    }
)
VALID_RECOMMENDATION_CATEGORIES: tuple[RecommendationCategory, ...] = (
    "breathing",
    "journaling",
    "mindfulness",
    "short_break",
    "gentle_activity",
    "reflective_writing",
    "positive_activity",
    "social_connection",
    "human_support",
    "general_check_in",
)
ALL_RECOMMENDATION_CATEGORIES: list[str] = sorted(VALID_RECOMMENDATION_CATEGORIES)
