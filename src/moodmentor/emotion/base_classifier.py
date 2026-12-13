"""Shared transformer inference utilities for BERT and DistilBERT emotion models."""

from __future__ import annotations

import time
from typing import Literal

import torch
from pydantic import BaseModel, Field

from moodmentor.config import get_settings
from moodmentor.emotion.intensity import IntensityEstimate, estimate_emotion_intensity
from moodmentor.emotion.model_loader import LoadedEmotionModel, ModelFamily, load_emotion_model
from moodmentor.ingestion.validation import validate_raw_text

UNCERTAINTY_NOTE = (
    "Emotion predictions are probabilistic estimates inferred from text patterns and may be "
    "inaccurate or incomplete. They do not represent clinical facts."
)


class EmotionPrediction(BaseModel):
    """Single emotion label prediction and its probability score."""

    label: str
    confidence: float
    above_threshold: bool = True


class EmotionResult(BaseModel):
    """Unified multi-label emotion classification result across BERT and DistilBERT."""

    emotions: list[EmotionPrediction] = Field(default_factory=list)
    all_scores: dict[str, float] = Field(default_factory=dict)
    primary_emotion: str | None = None
    is_low_confidence: bool = False
    confidence_note: str = UNCERTAINTY_NOTE
    intensity: IntensityEstimate
    model_name: Literal["bert", "distilbert"]
    model_id: str
    model_version: str
    is_multi_label: bool = False
    duration_ms: float
    status: str = "success"


def run_transformer_inference(
    texts: list[str],
    loaded: LoadedEmotionModel,
    *,
    confidence_threshold: float | None = None,
    low_confidence_floor: float | None = None,
    vader_compounds: list[float | None] | None = None,
    max_length: int = 256,
) -> list[EmotionResult]:
    """Run batched inference on a loaded BERT or DistilBERT model."""
    settings = get_settings()
    threshold = (
        confidence_threshold
        if confidence_threshold is not None
        else settings.emotion_confidence_threshold
    )
    floor = (
        low_confidence_floor
        if low_confidence_floor is not None
        else settings.emotion_low_confidence_floor
    )

    validated_texts = [validate_raw_text(t) for t in texts]
    start = time.perf_counter()

    encoded = loaded.tokenizer(
        validated_texts,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt",
    )
    encoded = {k: v.to(loaded.device) for k, v in encoded.items()}

    with torch.inference_mode():
        outputs = loaded.model(**encoded)
        logits = outputs.logits
        if loaded.is_multi_label:
            probs = torch.sigmoid(logits)
        else:
            probs = torch.softmax(logits, dim=-1)

    total_ms = (time.perf_counter() - start) * 1000.0
    per_item_ms = round(total_ms / max(len(validated_texts), 1), 2)

    probs_cpu = probs.detach().cpu().tolist()
    results: list[EmotionResult] = []

    for idx, row_probs in enumerate(probs_cpu):
        score_map = {
            loaded.id2label.get(label_idx, f"label_{label_idx}"): round(float(score), 4)
            for label_idx, score in enumerate(row_probs)
        }
        sorted_items = sorted(score_map.items(), key=lambda item: item[1], reverse=True)
        selected = [
            EmotionPrediction(label=label, confidence=score, above_threshold=True)
            for label, score in sorted_items
            if score >= threshold
        ]
        # Always surface the top candidate marked above_threshold=False when none cross threshold
        if not selected and sorted_items:
            top_label, top_score = sorted_items[0]
            selected = [
                EmotionPrediction(label=top_label, confidence=top_score, above_threshold=False)
            ]

        primary_label, primary_score = sorted_items[0] if sorted_items else (None, 0.0)
        is_low_conf = primary_score < floor
        vader_comp = vader_compounds[idx] if vader_compounds and idx < len(vader_compounds) else None
        intensity = estimate_emotion_intensity(
            score_map,
            vader_compound=vader_comp,
            low_confidence_floor=floor,
        )

        results.append(
            EmotionResult(
                emotions=selected,
                all_scores=score_map,
                primary_emotion=primary_label,
                is_low_confidence=is_low_conf,
                intensity=intensity,
                model_name=loaded.model_family,
                model_id=loaded.model_id,
                model_version=loaded.model_version,
                is_multi_label=loaded.is_multi_label,
                duration_ms=per_item_ms,
                status="low_confidence" if is_low_conf else "success",
            )
        )

    return results


def predict_with_family(
    text: str,
    model_family: ModelFamily,
    *,
    confidence_threshold: float | None = None,
    vader_compound: float | None = None,
    model_source_override: str | None = None,
) -> EmotionResult:
    """Predict emotions for a single text using the specified model family."""
    loaded = load_emotion_model(model_family, model_source_override=model_source_override)
    return run_transformer_inference(
        [text],
        loaded,
        confidence_threshold=confidence_threshold,
        vader_compounds=[vader_compound],
    )[0]

