"""Lightweight model path resolution and 7-class Ekman contract validation without importing torch."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal

from moodmentor.config import get_settings
from moodmentor.constants import EKMAN_LABEL_SET, EKMAN_LABELS
from moodmentor.exceptions import ModelUnavailableError

logger = logging.getLogger("moodmentor.emotion")

ModelFamily = Literal["bert", "distilbert"]

_LOCAL_CANDIDATE_DIRS: dict[ModelFamily, tuple[str, ...]] = {
    "distilbert": (
        "distilbert-goemotions-v2",
        "distilbert-goemotions-pilot",
        "distilbert-emotion",
    ),
    "bert": (
        "bert-goemotions-v2",
        "bert-goemotions-pilot",
        "bert-emotion",
    ),
}


def resolve_model_root(configured_path: Path) -> Path:
    """Resolve configured model directory, anchoring relative defaults to project root if needed."""
    if configured_path.is_absolute() or configured_path.exists():
        return configured_path
    repo_relative = Path(__file__).resolve().parents[3] / configured_path
    if configured_path == Path("models") and repo_relative.exists():
        return repo_relative
    return configured_path


def validate_ekman_label_mapping(
    raw_id2label: dict[Any, Any] | None,
    raw_label2id: dict[Any, Any] | None = None,
    num_labels: int | None = None,
) -> dict[int, str]:
    """Validate that a checkpoint defines exactly the 7 Ekman classes regardless of index order."""
    if not isinstance(raw_id2label, dict) or not raw_id2label:
        raise ValueError("Checkpoint config is missing a valid 'id2label' mapping.")

    id2label: dict[int, str] = {}
    for raw_idx, raw_label in raw_id2label.items():
        try:
            idx = int(raw_idx)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Non-integer id2label key '{raw_idx}'.") from exc
        label = str(raw_label).strip().lower()
        if not label:
            raise ValueError(f"Empty label name for index {idx}.")
        id2label[idx] = label

    expected_count = len(EKMAN_LABELS)
    if num_labels is not None and int(num_labels) != expected_count:
        raise ValueError(
            f"Expected {expected_count} Ekman output labels, but checkpoint defines {num_labels}."
        )
    if len(id2label) != expected_count or set(id2label.keys()) != set(range(expected_count)):
        raise ValueError(
            f"Expected contiguous indices 0..{expected_count - 1} in id2label, got {sorted(id2label.keys())}."
        )
    if set(id2label.values()) != EKMAN_LABEL_SET:
        raise ValueError(
            f"Checkpoint labels {sorted(id2label.values())} do not match the 7-class Ekman contract "
            f"{sorted(EKMAN_LABEL_SET)}."
        )

    if isinstance(raw_label2id, dict) and raw_label2id:
        normalized_l2i = {str(k).strip().lower(): int(v) for k, v in raw_label2id.items()}
        for idx, label in id2label.items():
            if normalized_l2i.get(label) != idx:
                raise ValueError(
                    f"Inconsistent label2id mapping for '{label}': expected {idx}, got {normalized_l2i.get(label)}."
                )

    return id2label


def validate_local_ekman_checkpoint(checkpoint_dir: Path) -> tuple[dict[int, str], str]:
    """Validate config, weights, tokenizer files, dimensions, and 7-class Ekman label mapping."""
    if not checkpoint_dir.is_dir():
        raise ValueError(f"Checkpoint directory '{checkpoint_dir}' does not exist.")

    config_path = checkpoint_dir / "config.json"
    if not config_path.is_file():
        raise ValueError(f"Missing 'config.json' in '{checkpoint_dir}'.")

    has_weights = (checkpoint_dir / "model.safetensors").is_file() or (
        checkpoint_dir / "pytorch_model.bin"
    ).is_file()
    if not has_weights:
        raise ValueError(
            f"Missing model weights ('model.safetensors' or 'pytorch_model.bin') in '{checkpoint_dir}'."
        )

    has_tokenizer = (
        (checkpoint_dir / "tokenizer.json").is_file()
        or (checkpoint_dir / "tokenizer_config.json").is_file()
    ) and ((checkpoint_dir / "vocab.txt").is_file() or (checkpoint_dir / "tokenizer.json").is_file())
    if not has_tokenizer:
        raise ValueError(f"Missing tokenizer files in '{checkpoint_dir}'.")

    try:
        config_data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unreadable config.json in '{checkpoint_dir}': {exc}") from exc

    id2label = validate_ekman_label_mapping(
        config_data.get("id2label"),
        config_data.get("label2id"),
        config_data.get("num_labels"),
    )

    version = f"local-finetuned:{checkpoint_dir.name}"
    meta_path = checkpoint_dir / "model_metadata.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta_ver = str(meta.get("version", "")).strip()
            if meta_ver:
                version = f"{meta_ver} ({checkpoint_dir.name})"
        except Exception:
            pass

    return id2label, version


def resolve_model_source(model_family: ModelFamily) -> tuple[str, str]:
    """Resolve and validate the preferred local 7-class Ekman model directory."""
    settings = get_settings()
    model_root = resolve_model_root(Path(settings.model_path))
    candidates = _LOCAL_CANDIDATE_DIRS[model_family]

    errors: list[str] = []
    for idx, folder_name in enumerate(candidates):
        local_dir = model_root / folder_name
        if not local_dir.exists():
            continue
        try:
            _, version = validate_local_ekman_checkpoint(local_dir)
            if idx > 0:
                logger.warning(
                    "Preferred %s checkpoint '%s' unavailable; using validated local 7-class fallback '%s'.",
                    model_family,
                    candidates[0],
                    local_dir,
                )
            return str(local_dir), version
        except ValueError as exc:
            errors.append(f"{local_dir}: {exc}")

    if model_family == "distilbert":
        detail = "; ".join(errors) if errors else (
            f"None of {', '.join(str(model_root / c) for c in candidates)} exist."
        )
        raise ModelUnavailableError(
            "Intended 7-class Ekman DistilBERT checkpoint is unavailable or incompatible "
            f"({detail}). Refusing to silently substitute the 6-class Hugging Face fallback "
            f"'{settings.distilbert_model_id}'."
        )

    if errors:
        raise ModelUnavailableError(
            f"Local BERT checkpoint under '{model_root}' failed 7-class Ekman validation "
            f"({'; '.join(errors)})."
        )

    logger.warning(
        "No local 7-class fine-tuned BERT checkpoint found under '%s'; using documented "
        "6-class pretrained Hugging Face model '%s'.",
        model_root,
        settings.bert_model_id,
    )
    return settings.bert_model_id, "pretrained-hf (6-class)"
