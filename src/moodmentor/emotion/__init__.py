"""Emotion classification package (BERT & DistilBERT)."""

from moodmentor.emotion.base_classifier import EmotionPrediction, EmotionResult
from moodmentor.emotion.bert_classifier import predict_bert_batch, predict_bert_emotions
from moodmentor.emotion.distilbert_classifier import (
    predict_distilbert_batch,
    predict_distilbert_emotions,
)
from moodmentor.emotion.emotion_service import predict_emotions, predict_emotions_batch
from moodmentor.emotion.intensity import IntensityEstimate, estimate_emotion_intensity
from moodmentor.emotion.model_loader import (
    EKMAN_LABELS,
    clear_model_cache,
    load_emotion_model,
)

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

