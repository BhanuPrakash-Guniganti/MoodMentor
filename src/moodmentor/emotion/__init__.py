"""Emotion classification package (BERT & DistilBERT) with lazy heavy imports."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from moodmentor.constants import EKMAN_LABELS

__all__ = [
    "EKMAN_LABELS",
    "EmotionPrediction",
    "EmotionResult",
    "IntensityEstimate",
    "clear_model_cache",
    "estimate_emotion_intensity",
    "load_emotion_model",
    "predict_bert_batch",
    "predict_bert_emotions",
    "predict_distilbert_batch",
    "predict_distilbert_emotions",
    "predict_emotions",
    "predict_emotions_batch",
]

_LAZY_ATTRS: dict[str, tuple[str, str]] = {
    "EmotionPrediction": ("moodmentor.emotion.base_classifier", "EmotionPrediction"),
    "EmotionResult": ("moodmentor.emotion.base_classifier", "EmotionResult"),
    "predict_bert_batch": ("moodmentor.emotion.bert_classifier", "predict_bert_batch"),
    "predict_bert_emotions": ("moodmentor.emotion.bert_classifier", "predict_bert_emotions"),
    "predict_distilbert_batch": (
        "moodmentor.emotion.distilbert_classifier",
        "predict_distilbert_batch",
    ),
    "predict_distilbert_emotions": (
        "moodmentor.emotion.distilbert_classifier",
        "predict_distilbert_emotions",
    ),
    "predict_emotions": ("moodmentor.emotion.emotion_service", "predict_emotions"),
    "predict_emotions_batch": ("moodmentor.emotion.emotion_service", "predict_emotions_batch"),
    "IntensityEstimate": ("moodmentor.emotion.intensity", "IntensityEstimate"),
    "estimate_emotion_intensity": ("moodmentor.emotion.intensity", "estimate_emotion_intensity"),
    "clear_model_cache": ("moodmentor.emotion.model_loader", "clear_model_cache"),
    "load_emotion_model": ("moodmentor.emotion.model_loader", "load_emotion_model"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY_ATTRS.get(name)
    if target is None:
        raise AttributeError(f"module 'moodmentor.emotion' has no attribute {name!r}")
    mod_name, attr_name = target
    value = getattr(import_module(mod_name), attr_name)
    globals()[name] = value
    return value
