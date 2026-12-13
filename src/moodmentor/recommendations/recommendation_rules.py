"""Transparent rule-based matching and safety checks for well-being recommendations."""

from __future__ import annotations

import re

from moodmentor.recommendations.recommendation_catalog import (
    CATALOG_BY_ID,
    RECOMMENDATION_CATALOG,
    CatalogItem,
)

# Explicit phrase patterns that warrant surfacing human support resources regardless of classifier score.
_URGENT_SUPPORT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(kill myself|end my life|want to die|suicid|self[- ]harm|hurt myself)\b", re.I),
    re.compile(r"\b(no reason to live|can'?t go on|hopeless and alone)\b", re.I),
)


def detect_urgent_support_signal(text: str | None) -> bool:
    """Detect explicit distress phrases requiring supportive human-care guidance.

    Note: Automated checks are supplementary safety aids and never diagnostic tools.
    """
    if not text:
        return False
    return any(pattern.search(text) for pattern in _URGENT_SUPPORT_PATTERNS)


def score_catalog_item(
    item: CatalogItem,
    *,
    predicted_emotions: list[tuple[str, float]],
    sentiment_label: str,
    intensity_level: str,
    preferred_categories: set[str],
    feedback_weights: dict[str, float],
) -> tuple[float, list[str]]:
    """Compute a deterministic relevance score and human-readable reason fragments."""
    score = 0.0
    reasons: list[str] = []

    matched_emotions: list[str] = []
    for emotion_label, conf in predicted_emotions:
        if emotion_label.lower() in item.target_emotions:
            score += conf * 2.0
            matched_emotions.append(f"{emotion_label} ({conf:.0%})")

    if matched_emotions:
        reasons.append(f"aligns with estimated emotion signal(s): {', '.join(matched_emotions)}")

    if sentiment_label.lower() in item.target_sentiments:
        score += 0.45
        reasons.append(f"fits the overall {sentiment_label.lower()} tone")

    if item.min_intensity == "high" and intensity_level != "high":
        score -= 1.0
    elif item.min_intensity == "high" and intensity_level == "high":
        score += 0.8
        reasons.append("surfaced for high estimated emotional intensity")

    if item.category in preferred_categories:
        score += 0.5
        reasons.append("matches your preferred activity categories")

    fb_delta = feedback_weights.get(item.category, 0.0)
    if fb_delta != 0.0:
        score += fb_delta
        if fb_delta > 0:
            reasons.append("prioritized based on your past helpful feedback")

    return round(score, 4), reasons


def get_uncertain_fallback_item() -> CatalogItem:
    """Return the neutral, non-prescriptive fallback suggestion for uncertain predictions."""
    return CATALOG_BY_ID["fallback-neutral-checkin"]


def get_human_support_item() -> CatalogItem:
    """Return the supportive human-care guidance item."""
    return CATALOG_BY_ID["support-human-care"]


def list_all_catalog_items() -> tuple[CatalogItem, ...]:
    """Return the full curated catalog."""
    return RECOMMENDATION_CATALOG

