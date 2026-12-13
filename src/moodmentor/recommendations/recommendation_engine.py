"""Contextual, optional, non-diagnostic recommendation engine."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

from moodmentor.recommendations.recommendation_catalog import (
    RECOMMENDATION_CATALOG,
    CatalogItem,
    RecommendationCategory,
)
from moodmentor.recommendations.recommendation_rules import (
    detect_urgent_support_signal,
    get_human_support_item,
    get_uncertain_fallback_item,
    score_catalog_item,
)

RECOMMENDATION_DISCLAIMER = (
    "These suggestions are optional well-being ideas, not medical advice, therapy, or a diagnosis. "
    "Emotion estimates may be inaccurate."
)


class RecommendationInput(BaseModel):
    """Validated emotion & context profile passed to the recommendation engine."""

    analysis_id: str | None = None
    emotions: dict[str, float] = Field(default_factory=dict)
    sentiment_label: Literal["positive", "negative", "neutral"] = "neutral"
    intensity_level: Literal["low", "moderate", "high", "undetermined"] = "undetermined"
    is_low_confidence: bool = False
    preferred_categories: list[str] = Field(default_factory=list)
    feedback_history: dict[str, int] = Field(
        default_factory=dict,
        description="Net feedback per category (+1 per accepted, -1 per rejected).",
    )
    source_text_for_safety_check: str | None = Field(
        default=None,
        description="Optional raw text checked strictly in-memory for urgent safety signals.",
    )
    max_recommendations: int = Field(default=3, ge=1, le=5)


class RecommendationOutput(BaseModel):
    """Single generated recommendation returned to API/dashboard/CLI callers."""

    recommendation_id: str
    catalog_id: str
    title: str
    description: str
    category: RecommendationCategory
    reason: str
    optional_action: str
    feedback_status: Literal["pending", "accepted", "rejected"] = "pending"
    disclaimer: str = RECOMMENDATION_DISCLAIMER


def _build_output(item: CatalogItem, reason: str) -> RecommendationOutput:
    return RecommendationOutput(
        recommendation_id=str(uuid.uuid4()),
        catalog_id=item.catalog_id,
        title=item.title,
        description=item.description,
        category=item.category,
        reason=reason,
        optional_action=item.optional_action,
    )


def generate_recommendations(
    payload: RecommendationInput,
    *,
    catalog_items: Sequence[CatalogItem] | None = None,
) -> list[RecommendationOutput]:
    """Generate ranked, optional well-being suggestions from an emotion profile.

    - Never recommends solely on a single low-confidence emotion prediction.
    - Returns a gentle, neutral fallback when predictions are uncertain.
    - Prioritizes human support guidance when explicit urgent distress cues are detected.
    """
    active_catalog = tuple(catalog_items) if catalog_items is not None else RECOMMENDATION_CATALOG
    by_id = {item.catalog_id: item for item in active_catalog}
    urgent_signal = detect_urgent_support_signal(payload.source_text_for_safety_check)

    sorted_emotions = sorted(
        payload.emotions.items(),
        key=lambda item: item[1],
        reverse=True,
    )
    top_conf = sorted_emotions[0][1] if sorted_emotions else 0.0
    uncertain = payload.is_low_confidence or top_conf < 0.40

    results: list[RecommendationOutput] = []
    if urgent_signal:
        support_item = by_id.get("support-human-care") or get_human_support_item()
        results.append(
            _build_output(
                support_item,
                "Surfaced as a supportive safety precaution because the text included signs of acute distress.",
            )
        )

    if uncertain and not urgent_signal:
        fallback = by_id.get("fallback-neutral-checkin") or get_uncertain_fallback_item()
        results.append(
            _build_output(
                fallback,
                "Emotion confidence is relatively low or mixed, so a neutral, optional check-in is offered instead of emotion-specific suggestions.",
            )
        )
        # Optionally add one general reflective/activity suggestion aligned with overall sentiment
        general_candidates = [
            item
            for item in active_catalog
            if item.catalog_id in {"reflective-values-prompt", "activity-gentle-walk"}
            and payload.sentiment_label in item.target_sentiments
        ]
        for item in general_candidates[: max(0, payload.max_recommendations - 1)]:
            results.append(
                _build_output(
                    item,
                    f"Offered gently based on overall {payload.sentiment_label} sentiment while emotion confidence remains uncertain.",
                )
            )
        return results[: payload.max_recommendations]

    preferred_set = {cat.strip().lower() for cat in payload.preferred_categories if cat}
    feedback_weights = {
        cat.strip().lower(): max(-0.8, min(0.8, count * 0.25))
        for cat, count in payload.feedback_history.items()
    }

    scored: list[tuple[float, CatalogItem, str]] = []
    used_ids = {r.catalog_id for r in results}
    for item in active_catalog:
        if item.catalog_id in used_ids or item.catalog_id == "fallback-neutral-checkin":
            continue
        score, reasons = score_catalog_item(
            item,
            predicted_emotions=sorted_emotions[:3],
            sentiment_label=payload.sentiment_label,
            intensity_level=payload.intensity_level,
            preferred_categories=preferred_set,
            feedback_weights=feedback_weights,
        )
        if score > 0.35:
            reason_text = (
                "Suggested optionally because it " + "; ".join(reasons) + "."
                if reasons
                else "Suggested optionally as a balanced well-being activity."
            )
            scored.append((score, item, reason_text))

    scored.sort(key=lambda entry: entry[0], reverse=True)
    for _, item, reason_text in scored:
        if len(results) >= payload.max_recommendations:
            break
        results.append(_build_output(item, reason_text))

    if not results:
        fallback = by_id.get("fallback-neutral-checkin") or get_uncertain_fallback_item()
        results.append(
            _build_output(
                fallback,
                "Provided as a neutral, optional suggestion when no specific rule crossed the relevance threshold.",
            )
        )

    return results

