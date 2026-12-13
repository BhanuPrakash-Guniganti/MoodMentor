"""Reproducible evaluation & comparison script for BERT, DistilBERT, and VADER."""

from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from datasets import Dataset, DatasetDict, load_from_disk
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from moodmentor.emotion.base_classifier import run_transformer_inference
from moodmentor.emotion.model_loader import EKMAN_LABELS, load_emotion_model
from moodmentor.sentiment.vader_analyzer import analyze_vader_sentiment


def _dir_size_mb(path_str: str) -> float | None:
    p = Path(path_str)
    if not p.exists():
        return None
    total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return round(total / (1024 * 1024), 2)


def evaluate_goemotions_split(
    model_family: str,
    dataset_dir: Path,
    *,
    split: str = "test",
    max_samples: int = 500,
    threshold: float = 0.30,
    batch_size: int = 32,
    model_source_override: str | None = None,
) -> dict[str, Any]:
    """Evaluate BERT or DistilBERT on GoEmotions Ekman labels."""
    dd: DatasetDict = load_from_disk(str(dataset_dir))
    ds = dd[split]
    if max_samples and len(ds) > max_samples:
        ds = ds.select(range(max_samples))

    loaded = load_emotion_model(model_family, model_source_override=model_source_override)  # type: ignore[arg-type]
    model_labels = list(loaded.id2label.values())
    eval_labels = [lbl for lbl in EKMAN_LABELS if lbl in set(model_labels)]

    texts = [str(row["text"]) for row in ds]
    y_true_full = np.array([row["labels"] for row in ds], dtype=int)
    ekman_col_indices = [list(EKMAN_LABELS).index(lbl) for lbl in eval_labels]
    y_true = y_true_full[:, ekman_col_indices]

    t0 = time.perf_counter()
    preds_all = []
    for start in range(0, len(texts), batch_size):
        chunk = texts[start : start + batch_size]
        res_chunk = run_transformer_inference(chunk, loaded, confidence_threshold=threshold)
        preds_all.extend(res_chunk)
    elapsed_sec = time.perf_counter() - t0

    y_pred = np.zeros_like(y_true)
    error_cases: list[dict[str, Any]] = []
    for i, res in enumerate(preds_all):
        for j, lbl in enumerate(eval_labels):
            if res.all_scores.get(lbl, 0.0) >= threshold:
                y_pred[i, j] = 1
        if len(error_cases) < 10 and not np.array_equal(y_true[i], y_pred[i]):
            true_names = [eval_labels[j] for j in range(len(eval_labels)) if y_true[i, j] == 1]
            pred_names = [eval_labels[j] for j in range(len(eval_labels)) if y_pred[i, j] == 1]
            error_cases.append(
                {
                    "text": texts[i][:140],
                    "true_labels": true_names,
                    "predicted_labels": pred_names,
                }
            )

    per_class: dict[str, dict[str, float]] = {}
    for j, lbl in enumerate(eval_labels):
        per_class[lbl] = {
            "precision": round(float(precision_score(y_true[:, j], y_pred[:, j], zero_division=0)), 4),
            "recall": round(float(recall_score(y_true[:, j], y_pred[:, j], zero_division=0)), 4),
            "f1": round(float(f1_score(y_true[:, j], y_pred[:, j], zero_division=0)), 4),
            "support": int(y_true[:, j].sum()),
        }

    return {
        "model_family": model_family,
        "model_id": loaded.model_id,
        "model_version": loaded.model_version,
        "model_size_mb": _dir_size_mb(loaded.model_id),
        "is_multi_label_head": loaded.is_multi_label,
        "evaluated_labels": eval_labels,
        "num_samples": len(texts),
        "threshold": threshold,
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "micro_f1": round(float(f1_score(y_true, y_pred, average="micro", zero_division=0)), 4),
        "macro_precision": round(
            float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "macro_recall": round(
            float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "exact_match_accuracy": round(float(np.mean(np.all(y_true == y_pred, axis=1))), 4),
        "inference_total_seconds": round(elapsed_sec, 3),
        "latency_ms_per_entry": round((elapsed_sec / max(len(texts), 1)) * 1000.0, 2),
        "per_class": per_class,
        "sample_error_cases": error_cases,
    }


_POS_EMOTIONS = {"joy", "love", "optimism", "admiration", "gratitude"}
_NEG_EMOTIONS = {"anger", "disgust", "fear", "sadness", "pessimism"}


def evaluate_semeval_polarity(
    dataset_dir: Path,
    max_samples: int = 500,
    *,
    source_overrides: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """Evaluate VADER and transformer polarity mapping on held-out SemEval binary subset."""
    if not (dataset_dir / "dataset_info.json").exists():
        return {"status": "unavailable", "reason": f"Dataset not prepared at {dataset_dir}"}

    ds: Dataset = load_from_disk(str(dataset_dir))
    if max_samples and len(ds) > max_samples:
        ds = ds.select(range(max_samples))

    texts = [row["text"] for row in ds]
    y_true = [int(row["polarity"]) for row in ds]
    y_pred_vader = [
        1 if analyze_vader_sentiment(t).scores.compound >= 0.0 else 0
        for t in texts
    ]

    result: dict[str, Any] = {
        "status": "evaluated",
        "num_samples": len(ds),
        "vader_polarity_accuracy": round(float(accuracy_score(y_true, y_pred_vader)), 4),
        "vader_macro_f1": round(float(f1_score(y_true, y_pred_vader, average="macro")), 4),
        "vader_confusion_matrix": confusion_matrix(y_true, y_pred_vader).tolist(),
        "models": {},
    }

    for family in ("distilbert", "bert"):
        override = (source_overrides or {}).get(family)
        loaded = load_emotion_model(family, model_source_override=override)  # type: ignore[arg-type]
        t0 = time.perf_counter()
        emo_preds = run_transformer_inference(texts, loaded, confidence_threshold=0.0)
        elapsed = time.perf_counter() - t0
        y_pred_model = []
        for res in emo_preds:
            pos_score = sum(res.all_scores.get(lbl, 0.0) for lbl in _POS_EMOTIONS)
            neg_score = sum(res.all_scores.get(lbl, 0.0) for lbl in _NEG_EMOTIONS)
            y_pred_model.append(1 if pos_score >= neg_score else 0)
        result["models"][family] = {
            "polarity_accuracy": round(float(accuracy_score(y_true, y_pred_model)), 4),
            "macro_f1": round(float(f1_score(y_true, y_pred_model, average="macro")), 4),
            "confusion_matrix": confusion_matrix(y_true, y_pred_model).tolist(),
            "elapsed_seconds": round(elapsed, 3),
        }

    return result


def evaluate_isear(
    model_family: str,
    dataset_dir: Path,
    max_samples: int = 500,
    *,
    model_source_override: str | None = None,
) -> dict[str, Any]:
    """Evaluate cross-domain generalization on held-out ISEAR data."""
    if not (dataset_dir / "dataset_info.json").exists():
        return {"status": "unavailable", "reason": f"Dataset not prepared at {dataset_dir}"}

    ds: Dataset = load_from_disk(str(dataset_dir))
    if max_samples and len(ds) > max_samples:
        ds = ds.select(range(max_samples))

    loaded = load_emotion_model(model_family, model_source_override=model_source_override)  # type: ignore[arg-type]
    model_labels = set(loaded.id2label.values())

    filtered = [row for row in ds if row["emotion"] in model_labels]
    if not filtered:
        return {"status": "skipped", "reason": "No overlapping labels with loaded model."}

    texts = [row["text"] for row in filtered]
    y_true = [row["emotion"] for row in filtered]
    results = run_transformer_inference(texts, loaded, confidence_threshold=0.0)
    y_pred = [res.primary_emotion or "unknown" for res in results]

    labels = sorted(set(y_true))
    return {
        "status": "evaluated",
        "model_family": model_family,
        "num_samples": len(filtered),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 4),
        "classification_report": classification_report(
            y_true, y_pred, labels=labels, output_dict=True, zero_division=0
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate MoodMentor emotion and sentiment models.")
    parser.add_argument("--goemotions-dir", type=Path, default=Path("datasets/prepared/goemotions"))
    parser.add_argument("--semeval-dir", type=Path, default=Path("datasets/prepared/semeval_binary"))
    parser.add_argument("--isear-dir", type=Path, default=Path("datasets/prepared/isear"))
    parser.add_argument("--max-samples", type=int, default=500)
    parser.add_argument("--distilbert-source", default=None)
    parser.add_argument("--bert-source", default=None)
    parser.add_argument("--output", type=Path, default=Path("models/evaluation_report.json"))
    args = parser.parse_args()

    overrides = {"distilbert": args.distilbert_source, "bert": args.bert_source}

    report: dict[str, Any] = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "torch_version": torch.__version__,
            "device": "cuda" if torch.cuda.is_available() else "cpu",
        },
        "goemotions": {},
        "semeval_binary": evaluate_semeval_polarity(
            args.semeval_dir,
            max_samples=args.max_samples,
            source_overrides=overrides,
        ),
        "isear": {},
    }

    for family in ("distilbert", "bert"):
        if (args.goemotions_dir / "dataset_dict.json").exists():
            report["goemotions"][family] = evaluate_goemotions_split(
                family,
                args.goemotions_dir,
                max_samples=args.max_samples,
                model_source_override=overrides[family],
            )
        report["isear"][family] = evaluate_isear(
            family,
            args.isear_dir,
            max_samples=args.max_samples,
            model_source_override=overrides[family],
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

