"""Milestone 2 tests: emotion classification interface, intensity, and data prep."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch
from training.data_preparation import encode_goemotions_ekman, normalize_dataset_text

from moodmentor.config import reset_settings_cache
from moodmentor.emotion import (
    EKMAN_LABELS,
    estimate_emotion_intensity,
    predict_emotions,
)
from moodmentor.emotion.base_classifier import run_transformer_inference
from moodmentor.emotion.model_loader import (
    LoadedEmotionModel,
    resolve_model_source,
    validate_local_ekman_checkpoint,
)
from moodmentor.exceptions import ModelUnavailableError, ValidationError


class _DummyTokenizer:
    def __call__(self, texts, **_kwargs):
        batch = len(texts)
        return {
            "input_ids": torch.ones((batch, 4), dtype=torch.long),
            "attention_mask": torch.ones((batch, 4), dtype=torch.long),
        }


class _DummyModel(torch.nn.Module):
    def __init__(self, logits: torch.Tensor) -> None:
        super().__init__()
        self._logits = logits

    def forward(self, **_kwargs):
        return SimpleNamespace(logits=self._logits)


def test_intensity_estimate_levels_and_disclaimer() -> None:
    high = estimate_emotion_intensity({"sadness": 0.88, "neutral": 0.05}, vader_compound=-0.8)
    assert high.level == "high"
    assert "NOT a clinically validated" in high.disclaimer

    mod = estimate_emotion_intensity({"joy": 0.55}, vader_compound=0.45)
    assert mod.level == "moderate"

    low = estimate_emotion_intensity({"joy": 0.20, "neutral": 0.70}, vader_compound=0.05)
    assert low.level == "undetermined"


def test_multilabel_transformer_inference_returns_multiple_emotions() -> None:
    # Logits designed so sigmoid produces > 0.5 for anger and sadness simultaneously
    logits = torch.tensor([[1.8, -2.0, -1.5, -2.5, 1.4, -2.0, -3.0]], dtype=torch.float32)
    loaded = LoadedEmotionModel(
        model_family="distilbert",
        model_id="dummy-multilabel",
        model_version="test",
        tokenizer=_DummyTokenizer(),
        model=_DummyModel(logits),
        id2label={i: label for i, label in enumerate(EKMAN_LABELS)},
        is_multi_label=True,
        device=torch.device("cpu"),
    )
    results = run_transformer_inference(
        ["I feel angry and deeply disappointed."],
        loaded,
        confidence_threshold=0.35,
        vader_compounds=[-0.7],
    )
    assert len(results) == 1
    res = results[0]
    predicted_labels = {e.label for e in res.emotions}
    assert {"anger", "sadness"}.issubset(predicted_labels)
    assert res.is_multi_label is True
    assert res.is_low_confidence is False
    assert res.intensity.level in {"moderate", "high"}


def test_low_confidence_inference_flagged() -> None:
    logits = torch.tensor([[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]], dtype=torch.float32)
    loaded = LoadedEmotionModel(
        model_family="bert",
        model_id="dummy-singlelabel",
        model_version="test",
        tokenizer=_DummyTokenizer(),
        model=_DummyModel(logits),
        id2label={i: label for i, label in enumerate(EKMAN_LABELS)},
        is_multi_label=False,
        device=torch.device("cpu"),
    )
    res = run_transformer_inference(["Just an ordinary ambiguous note."], loaded)[0]
    assert res.is_low_confidence is True
    assert res.status == "low_confidence"


def test_invalid_model_name_and_unavailable_source() -> None:
    with pytest.raises(ValidationError):
        predict_emotions("Hello world", model_name="unknown_model")

    with pytest.raises(ModelUnavailableError):
        predict_emotions(
            "Hello world",
            model_name="distilbert",
            model_source_override="nonexistent/local/model_path_12345",
        )


def test_goemotions_ekman_mapping_preserves_multilabel_targets() -> None:
    # index 2 = anger, index 17 = joy, index 27 = neutral
    vec = encode_goemotions_ekman([2, 17])
    assert vec[list(EKMAN_LABELS).index("anger")] == 1.0
    assert vec[list(EKMAN_LABELS).index("joy")] == 1.0
    assert sum(vec) == 2.0
    assert normalize_dataset_text("  Hello   world! \n ") == "Hello world!"


def test_resolve_model_source_prefers_restored_v2_and_validates_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MODEL_PATH", raising=False)
    reset_settings_cache()
    try:
        source, version = resolve_model_source("distilbert")
        source_path = Path(source)
        assert source_path.name == "distilbert-goemotions-v2"
        assert source_path.is_dir()
        assert "distilbert-goemotions-v2" in version
        id2label, _ = validate_local_ekman_checkpoint(source_path)
        assert len(id2label) == 7
        assert set(id2label.values()) == set(EKMAN_LABELS)
    finally:
        reset_settings_cache()


def test_resolve_model_source_accepts_reordered_ekman_labels_and_rejects_six_class(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Empty MODEL_PATH must NOT silently fall back to 6-class Hugging Face model
    monkeypatch.setenv("MODEL_PATH", str(tmp_path))
    reset_settings_cache()
    try:
        with pytest.raises(ModelUnavailableError, match="Refusing to silently substitute"):
            resolve_model_source("distilbert")

        # 2. 6-class checkpoint under distilbert-goemotions-v2 must be rejected
        six_dir = tmp_path / "distilbert-goemotions-v2"
        six_dir.mkdir()
        (six_dir / "model.safetensors").write_bytes(b"stub")
        (six_dir / "tokenizer.json").write_text("{}", encoding="utf-8")
        (six_dir / "tokenizer_config.json").write_text("{}", encoding="utf-8")
        six_labels = ["sadness", "joy", "love", "anger", "fear", "surprise"]
        (six_dir / "config.json").write_text(
            json.dumps(
                {
                    "id2label": {str(i): lbl for i, lbl in enumerate(six_labels)},
                    "label2id": {lbl: i for i, lbl in enumerate(six_labels)},
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ModelUnavailableError, match="Refusing to silently substitute"):
            resolve_model_source("distilbert")

        # 3. Permuted 7-class Ekman label order must be accepted without assuming fixed indices
        reordered = list(reversed(EKMAN_LABELS))
        (six_dir / "config.json").write_text(
            json.dumps(
                {
                    "id2label": {str(i): lbl for i, lbl in enumerate(reordered)},
                    "label2id": {lbl: i for i, lbl in enumerate(reordered)},
                }
            ),
            encoding="utf-8",
        )
        resolved_src, _ = resolve_model_source("distilbert")
        assert Path(resolved_src) == six_dir
        id2label, _ = validate_local_ekman_checkpoint(six_dir)
        assert id2label == {i: lbl for i, lbl in enumerate(reordered)}
    finally:
        reset_settings_cache()

