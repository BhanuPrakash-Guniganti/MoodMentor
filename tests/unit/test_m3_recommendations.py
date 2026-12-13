"""Milestone 3 unit tests for the curated well-being recommendation engine."""

from __future__ import annotations

from moodmentor.recommendations import (
    RECOMMENDATION_DISCLAIMER,
    RecommendationInput,
    generate_recommendations,
)


def test_high_confidence_stress_returns_practical_non_diagnostic_suggestions() -> None:
    recs = generate_recommendations(
        RecommendationInput(
            emotions={"fear": 0.78, "sadness": 0.42},
            sentiment_label="negative",
            intensity_level="moderate",
            is_low_confidence=False,
            max_recommendations=3,
        )
    )
    assert 1 <= len(recs) <= 3
    categories = {r.category for r in recs}
    assert categories & {"breathing", "mindfulness", "short_break", "journaling"}
    for rec in recs:
        assert rec.disclaimer == RECOMMENDATION_DISCLAIMER
        assert "diagnos" not in rec.description.lower()


def test_low_confidence_returns_neutral_fallback() -> None:
    recs = generate_recommendations(
        RecommendationInput(
            emotions={"anger": 0.22, "neutral": 0.21},
            sentiment_label="neutral",
            intensity_level="undetermined",
            is_low_confidence=True,
            max_recommendations=2,
        )
    )
    assert recs[0].catalog_id == "fallback-neutral-checkin"
    assert "uncertain" in recs[0].reason.lower() or "low" in recs[0].reason.lower()


def test_urgent_distress_signal_surfaces_human_support_first() -> None:
    recs = generate_recommendations(
        RecommendationInput(
            emotions={"sadness": 0.65},
            sentiment_label="negative",
            intensity_level="high",
            source_text_for_safety_check="I feel overwhelmed and sometimes want to hurt myself.",
            max_recommendations=3,
        )
    )
    assert recs[0].category == "human_support"
    assert "988" in recs[0].description


def test_preferences_and_feedback_adjust_ranking() -> None:
    recs = generate_recommendations(
        RecommendationInput(
            emotions={"sadness": 0.65},
            sentiment_label="negative",
            intensity_level="moderate",
            preferred_categories=["gentle_activity"],
            feedback_history={"gentle_activity": 3, "breathing": -3},
            max_recommendations=2,
        )
    )
    assert any(r.category == "gentle_activity" for r in recs)

