"""DistilBERT emotion classifier interface."""

from __future__ import annotations

from moodmentor.emotion.base_classifier import (
    EmotionResult,
    predict_with_family,
    run_transformer_inference,
)
from moodmentor.emotion.model_loader import load_emotion_model


def predict_distilbert_emotions(
    text: str,
    *,
    confidence_threshold: float | None = None,
    vader_compound: float | None = None,
    model_source_override: str | None = None,
) -> EmotionResult:
    """Run emotion classification using the configured DistilBERT model."""
    return predict_with_family(
        text,
        "distilbert",
        confidence_threshold=confidence_threshold,
        vader_compound=vader_compound,
        model_source_override=model_source_override,
    )


def predict_distilbert_batch(
    texts: list[str],
    *,
    confidence_threshold: float | None = None,
    vader_compounds: list[float | None] | None = None,
    model_source_override: str | None = None,
) -> list[EmotionResult]:
    """Run batched emotion classification using the configured DistilBERT model."""
    loaded = load_emotion_model("distilbert", model_source_override=model_source_override)
    return run_transformer_inference(
        texts,
        loaded,
        confidence_threshold=confidence_threshold,
        vader_compounds=vader_compounds,
    )

