"""Reproducible dataset preparation for GoEmotions, SemEval-2018 Task 1, and ISEAR."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from datasets import Dataset, DatasetDict, load_dataset

from moodmentor.emotion.model_loader import EKMAN_LABELS

# Official Google Research GoEmotions Ekman taxonomy mapping (27 emotions + neutral -> 7 labels).
GOEMOTIONS_28_LABELS: tuple[str, ...] = (
    "admiration",
    "amusement",
    "anger",
    "annoyance",
    "approval",
    "caring",
    "confusion",
    "curiosity",
    "desire",
    "disappointment",
    "disapproval",
    "disgust",
    "embarrassment",
    "excitement",
    "fear",
    "gratitude",
    "grief",
    "joy",
    "love",
    "nervousness",
    "optimism",
    "pride",
    "realization",
    "relief",
    "remorse",
    "sadness",
    "surprise",
    "neutral",
)

GOEMOTIONS_TO_EKMAN: dict[str, str] = {
    "anger": "anger",
    "annoyance": "anger",
    "disapproval": "anger",
    "disgust": "disgust",
    "fear": "fear",
    "nervousness": "fear",
    "joy": "joy",
    "amusement": "joy",
    "approval": "joy",
    "excitement": "joy",
    "gratitude": "joy",
    "love": "joy",
    "optimism": "joy",
    "relief": "joy",
    "pride": "joy",
    "admiration": "joy",
    "desire": "joy",
    "caring": "joy",
    "sadness": "sadness",
    "disappointment": "sadness",
    "embarrassment": "sadness",
    "grief": "sadness",
    "remorse": "sadness",
    "surprise": "surprise",
    "realization": "surprise",
    "confusion": "surprise",
    "curiosity": "surprise",
    "neutral": "neutral",
}

EKMAN_INDEX: dict[str, int] = {label: idx for idx, label in enumerate(EKMAN_LABELS)}
_WS_RE = re.compile(r"\s+")


def normalize_dataset_text(text: str) -> str:
    """Clean extraneous whitespace and ISEAR line-break artifacts while preserving meaning."""
    cleaned = (text or "").replace("\u00e1\n", " ").replace("á\n", " ")
    return _WS_RE.sub(" ", cleaned).strip()


def encode_goemotions_ekman(label_ids: list[int]) -> list[float]:
    """Convert GoEmotions label IDs into a multi-hot float vector over EKMAN_LABELS."""
    vec = [0.0] * len(EKMAN_LABELS)
    for lid in label_ids:
        if 0 <= lid < len(GOEMOTIONS_28_LABELS):
            raw_name = GOEMOTIONS_28_LABELS[lid]
            ekman_name = GOEMOTIONS_TO_EKMAN[raw_name]
            vec[EKMAN_INDEX[ekman_name]] = 1.0
    if sum(vec) == 0.0:
        vec[EKMAN_INDEX["neutral"]] = 1.0
    return vec


def prepare_goemotions(
    output_dir: Path = Path("datasets/prepared/goemotions"),
    *,
    max_train_samples: int | None = None,
    max_eval_samples: int | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Load GoEmotions (simplified), map to Ekman multi-label targets, and save splits."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw: DatasetDict = load_dataset("google-research-datasets/go_emotions", "simplified")

    def _transform(example: dict[str, Any]) -> dict[str, Any]:
        return {
            "text": normalize_dataset_text(example["text"]),
            "labels": encode_goemotions_ekman(example["labels"]),
        }

    prepared_splits: dict[str, Dataset] = {}
    counts: dict[str, int] = {}

    for split_name in ("train", "validation", "test"):
        ds = raw[split_name].filter(lambda row: bool(row.get("text", "").strip()))
        ds = ds.map(_transform, remove_columns=[c for c in ds.column_names if c not in {"text", "labels"}])
        if split_name == "train" and max_train_samples is not None and len(ds) > max_train_samples:
            ds = ds.shuffle(seed=seed).select(range(max_train_samples))
        if split_name != "train" and max_eval_samples is not None and len(ds) > max_eval_samples:
            ds = ds.shuffle(seed=seed).select(range(max_eval_samples))
        prepared_splits[split_name] = ds
        counts[split_name] = len(ds)

    prepared_dd = DatasetDict(prepared_splits)
    prepared_dd.save_to_disk(str(output_dir))

    meta = {
        "dataset": "google-research-datasets/go_emotions (simplified)",
        "license": "Apache-2.0",
        "taxonomy": list(EKMAN_LABELS),
        "split_counts": counts,
        "seed": seed,
        "leakage_policy": "Preserves official GoEmotions train/validation/test partitions.",
    }
    (output_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def prepare_semeval_binary(
    output_dir: Path = Path("datasets/prepared/semeval_binary"),
) -> dict[str, Any]:
    """Load SemEval-2018 Task 1 English mirror for held-out binary polarity evaluation."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset_source = "vibhorag101/sem_eval_2018_task_1_english_cleaned_labels"
    try:
        raw = load_dataset(dataset_source)
        split_ds = raw["test"] if "test" in raw else raw["validation"]
    except Exception as exc:
        meta = {
            "dataset": dataset_source,
            "status": "unavailable",
            "error": str(exc),
            "note": (
                "SemEval-2018 Task 1 could not be downloaded automatically from Hugging Face. "
                "Provide local CSV under datasets/semeval_binary.csv if needed."
            ),
        }
        (output_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta

    pos_cols = [c for c in ("joy", "love", "optimism") if c in split_ds.column_names]
    neg_cols = [
        c for c in ("anger", "disgust", "fear", "pessimism", "sadness") if c in split_ds.column_names
    ]

    records: list[dict[str, Any]] = []
    for row in split_ds:
        text = normalize_dataset_text(row.get("text") or row.get("Tweet") or "")
        if not text:
            continue
        has_pos = any(bool(row.get(c)) for c in pos_cols)
        has_neg = any(bool(row.get(c)) for c in neg_cols)
        if has_pos and not has_neg:
            records.append({"text": text, "polarity": 1})
        elif has_neg and not has_pos:
            records.append({"text": text, "polarity": 0})

    ds = Dataset.from_list(records)
    ds.save_to_disk(str(output_dir))
    meta = {
        "dataset": f"{dataset_source} (test split)",
        "status": "ready",
        "num_examples": len(ds),
        "positive_count": sum(1 for r in records if r["polarity"] == 1),
        "negative_count": sum(1 for r in records if r["polarity"] == 0),
        "note": "Used exclusively for held-out binary polarity evaluation; never mixed into training.",
    }
    (output_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def prepare_isear_eval(
    output_dir: Path = Path("datasets/prepared/isear"),
    local_csv_path: Path = Path("datasets/isear.csv"),
) -> dict[str, Any]:
    """Load held-out ISEAR dataset for cross-domain generalization evaluation."""
    output_dir.mkdir(parents=True, exist_ok=True)
    overlapping_emotions = {"joy", "fear", "anger", "sadness", "disgust"}

    rows: list[dict[str, Any]] = []
    source_desc = ""

    if local_csv_path.exists():
        import csv

        with local_csv_path.open("r", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                emo = str(row.get("emotion") or row.get("Field1") or "").strip().lower()
                text = normalize_dataset_text(str(row.get("text") or row.get("SIT") or ""))
                if text and emo in overlapping_emotions:
                    rows.append({"text": text, "emotion": emo})
        source_desc = str(local_csv_path)
    else:
        try:
            ds_raw = load_dataset("dalopeza98/isear-cleaned-dataset")
            eval_split = ds_raw["test"] if "test" in ds_raw else next(iter(ds_raw.values()))
            label_feature = eval_split.features.get("label")
            names = getattr(label_feature, "names", None)
            for row in eval_split:
                raw_lbl = row.get("label")
                emo = (
                    names[int(raw_lbl)].lower()
                    if names and isinstance(raw_lbl, int)
                    else str(raw_lbl).strip().lower()
                )
                text = normalize_dataset_text(str(row.get("text") or ""))
                if text and emo in overlapping_emotions:
                    rows.append({"text": text, "emotion": emo})
            source_desc = "dalopeza98/isear-cleaned-dataset (held-out test split)"
        except Exception:
            rows = []

    if not rows:
        meta = {
            "dataset": "ISEAR",
            "status": "unavailable",
            "note": (
                "ISEAR dataset was not found locally at datasets/isear.csv and could not be "
                "downloaded from Hugging Face. Place a CSV with columns 'text,emotion' at "
                "datasets/isear.csv to run ISEAR generalization evaluation."
            ),
        }
        (output_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta

    ds = Dataset.from_list(rows)
    ds.save_to_disk(str(output_dir))
    meta = {
        "dataset": f"ISEAR ({source_desc})",
        "status": "ready",
        "num_examples": len(ds),
        "evaluated_labels": sorted(overlapping_emotions),
        "note": "Held-out evaluation only; shame/guilt omitted because Ekman taxonomy has no exact equivalent.",
    }
    (output_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


if __name__ == "__main__":
    summary = {
        "goemotions": prepare_goemotions(),
        "semeval_binary": prepare_semeval_binary(),
        "isear": prepare_isear_eval(),
    }
    print(json.dumps(summary, indent=2))

