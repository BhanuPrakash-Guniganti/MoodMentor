"""Common emotion inference service supporting BERT and DistilBERT selection."""

from __future__ import annotations

from moodmentor.config import get_settings
from moodmentor.emotion.base_classifier import EmotionResult, run_transformer_inference
from moodmentor.emotion.bert_classifier import predict_bert_emotions
from moodmentor.emotion.distilbert_classifier import predict_distilbert_emotions
from moodmentor.emotion.model_loader import ModelFamily, load_emotion_model
from moodmentor.exceptions import ValidationError


def _validate_model_name(model_name: str | None) -> ModelFamily:
    resolved = (model_name or get_settings().model_name).strip().lower()
    if resolved not in ("bert", "distilbert"):
        raise ValidationError(
            f"Unsupported emotion model '{model_name}'. Choose 'bert' or 'distilbert'."
        )
    return resolved  # type: ignore[return-value]


def predict_emotions(
    text: str,
    model_name: str | None = None,
    *,
    confidence_threshold: float | None = None,
    vader_compound: float | None = None,
    model_source_override: str | None = None,
) -> EmotionResult:
    """Unified public interface: predict_emotions(text, model_name) -> EmotionResult."""
    family = _validate_model_name(model_name)
    if family == "bert":
        return predict_bert_emotions(
            text,
            confidence_threshold=confidence_threshold,
            vader_compound=vader_compound,
            model_source_override=model_source_override,
        )
    return predict_distilbert_emotions(
        text,
        confidence_threshold=confidence_threshold,
        vader_compound=vader_compound,
        model_source_override=model_source_override,
    )


def predict_emotions_batch(
    texts: list[str],
    model_name: str | None = None,
    *,
    batch_size: int = 32,
    confidence_threshold: float | None = None,
    vader_compounds: list[float | None] | None = None,
    model_source_override: str | None = None,
) -> list[EmotionResult]:
    """Run mini-batched emotion classification for high-throughput batch processing."""
    family = _validate_model_name(model_name)
    loaded = load_emotion_model(family, model_source_override=model_source_override)
    results: list[EmotionResult] = []
    for start in range(0, len(texts), batch_size):
        chunk = texts[start : start + batch_size]
        comp_chunk = (
            vader_compounds[start : start + batch_size] if vader_compounds is not None else None
        )
        results.extend(
            run_transformer_inference(
                chunk,
                loaded,
                confidence_threshold=confidence_threshold,
                vader_compounds=comp_chunk,
            )
        )
    return results

