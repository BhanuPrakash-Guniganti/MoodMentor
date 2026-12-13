"""Thread-safe model loading and caching for BERT and DistilBERT emotion classifiers."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

from moodmentor.constants import EKMAN_LABEL_SET, EKMAN_LABELS
from moodmentor.emotion.model_registry import (
    _LOCAL_CANDIDATE_DIRS,
    ModelFamily,
    resolve_model_source,
    validate_local_ekman_checkpoint,
)
from moodmentor.emotion.model_registry import (
    resolve_model_root as _resolve_model_root,
)
from moodmentor.emotion.model_registry import (
    validate_ekman_label_mapping as _validate_ekman_label_mapping,
)
from moodmentor.exceptions import ModelUnavailableError

logger = logging.getLogger("moodmentor.emotion")

_MODEL_LOAD_LOCK = Lock()
_MODEL_CACHE: dict[tuple[ModelFamily, str | None], LoadedEmotionModel] = {}

__all__ = [
    "EKMAN_LABELS",
    "EKMAN_LABEL_SET",
    "LoadedEmotionModel",
    "ModelFamily",
    "_LOCAL_CANDIDATE_DIRS",
    "_resolve_model_root",
    "_validate_ekman_label_mapping",
    "clear_model_cache",
    "load_emotion_model",
    "resolve_model_source",
    "validate_local_ekman_checkpoint",
]


@dataclass
class LoadedEmotionModel:
    """Container for a loaded Hugging Face sequence classifier and tokenizer."""

    model_family: ModelFamily
    model_id: str
    model_version: str
    tokenizer: Any
    model: Any
    id2label: dict[int, str]
    is_multi_label: bool
    device: Any


def load_emotion_model(
    model_family: ModelFamily = "distilbert",
    model_source_override: str | None = None,
) -> LoadedEmotionModel:
    """Thread-safely load and cache a BERT or DistilBERT emotion model and tokenizer."""
    cache_key = (model_family, model_source_override)
    cached = _MODEL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    with _MODEL_LOAD_LOCK:
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached

        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        source, version = (
            (model_source_override, "custom")
            if model_source_override
            else resolve_model_source(model_family)
        )

        try:
            try:
                tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True)
                model = AutoModelForSequenceClassification.from_pretrained(
                    source, local_files_only=True
                )
            except OSError:
                if Path(source).exists():
                    raise
                tokenizer = AutoTokenizer.from_pretrained(source)
                model = AutoModelForSequenceClassification.from_pretrained(source)
        except Exception as exc:
            raise ModelUnavailableError(
                f"Unable to load {model_family} emotion model from '{source}'. "
                "Ensure the local checkpoint exists or Hugging Face Hub is accessible."
            ) from exc

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model.to(device)
        model.eval()

        raw_id2label = getattr(model.config, "id2label", {}) or {}
        if model_family == "distilbert" and model_source_override is None:
            try:
                id2label = _validate_ekman_label_mapping(
                    raw_id2label,
                    getattr(model.config, "label2id", None),
                    getattr(model.config, "num_labels", None),
                )
            except ValueError as exc:
                raise ModelUnavailableError(
                    f"Loaded DistilBERT model from '{source}' violates the 7-class Ekman contract: {exc}"
                ) from exc
        else:
            id2label = {int(k): str(v).lower() for k, v in raw_id2label.items()}

        problem_type = getattr(model.config, "problem_type", None)
        is_multi_label = problem_type == "multi_label_classification"

        logger.info(
            "Loaded emotion model family=%s source=%s version=%s device=%s multi_label=%s",
            model_family,
            source,
            version,
            device.type,
            is_multi_label,
        )

        loaded = LoadedEmotionModel(
            model_family=model_family,
            model_id=source,
            model_version=version,
            tokenizer=tokenizer,
            model=model,
            id2label=id2label,
            is_multi_label=is_multi_label,
            device=device,
        )
        _MODEL_CACHE[cache_key] = loaded
        return loaded


def clear_model_cache() -> None:
    """Clear cached models (useful in tests or when switching checkpoints)."""
    with _MODEL_LOAD_LOCK:
        _MODEL_CACHE.clear()


load_emotion_model.cache_clear = clear_model_cache  # type: ignore[attr-defined]
