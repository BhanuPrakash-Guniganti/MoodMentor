"""Shared training utilities for BERT and DistilBERT multi-label GoEmotions models."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from datasets import DatasetDict, load_from_disk
from sklearn.metrics import f1_score, precision_score, recall_score
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
    set_seed,
)

from moodmentor.emotion.model_loader import EKMAN_LABELS


class MultiLabelDataCollator(DataCollatorWithPadding):
    """Data collator ensuring multi-label target vectors remain float32 for BCEWithLogitsLoss."""

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        batch = super().__call__(features)
        if "labels" in batch:
            batch["labels"] = batch["labels"].to(torch.float32)
        return batch


def compute_multilabel_metrics(eval_pred: tuple[np.ndarray, np.ndarray], threshold: float = 0.35) -> dict[str, float]:
    """Compute macro/micro F1, precision, recall, and subset accuracy for multi-label logits."""
    logits, labels = eval_pred
    probs = 1.0 / (1.0 + np.exp(-logits))
    preds = (probs >= threshold).astype(int)
    targets = labels.astype(int)

    macro_f1 = f1_score(targets, preds, average="macro", zero_division=0)
    micro_f1 = f1_score(targets, preds, average="micro", zero_division=0)
    macro_prec = precision_score(targets, preds, average="macro", zero_division=0)
    macro_rec = recall_score(targets, preds, average="macro", zero_division=0)
    exact_match = float(np.mean(np.all(preds == targets, axis=1)))

    return {
        "macro_f1": round(float(macro_f1), 4),
        "micro_f1": round(float(micro_f1), 4),
        "macro_precision": round(float(macro_prec), 4),
        "macro_recall": round(float(macro_rec), 4),
        "exact_match_accuracy": round(exact_match, 4),
    }


class WeightedMultiLabelTrainer(Trainer):
    """Trainer applying per-class pos_weight in BCEWithLogitsLoss for class imbalance."""

    def __init__(self, *args: Any, pos_weight: torch.Tensor | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.pos_weight = pos_weight

    def compute_loss(
        self,
        model: torch.nn.Module,
        inputs: dict[str, torch.Tensor],
        return_outputs: bool = False,
        num_items_in_batch: int | None = None,
    ) -> Any:
        labels = inputs.pop("labels")
        outputs = model(**inputs)
        logits = outputs.logits
        if self.pos_weight is not None:
            loss_fct = torch.nn.BCEWithLogitsLoss(pos_weight=self.pos_weight.to(logits.device))
        else:
            loss_fct = torch.nn.BCEWithLogitsLoss()
        loss = loss_fct(logits, labels.to(logits.dtype))
        return (loss, outputs) if return_outputs else loss


def _compute_pos_weights(train_dataset: Any, num_labels: int) -> torch.Tensor:
    labels_np = np.array(train_dataset["labels"], dtype=np.float32)
    pos_counts = np.maximum(labels_np.sum(axis=0), 1.0)
    neg_counts = np.maximum(len(labels_np) - pos_counts, 1.0)
    weights = np.clip(neg_counts / pos_counts, 1.0, 6.0)
    return torch.tensor(weights, dtype=torch.float32)


def train_emotion_model(
    *,
    model_family: str,
    pretrained_model_id: str,
    dataset_dir: Path,
    output_dir: Path,
    epochs: int = 3,
    batch_size: int = 16,
    learning_rate: float = 2e-5,
    max_length: int = 128,
    seed: int = 42,
    max_train_samples: int | None = None,
    max_eval_samples: int | None = None,
    use_pos_weight: bool = False,
) -> dict[str, Any]:
    """Fine-tune a transformer model for multi-label GoEmotions-Ekman classification."""
    set_seed(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    dd: DatasetDict = load_from_disk(str(dataset_dir))
    train_ds = dd["train"]
    val_ds = dd["validation"]

    if max_train_samples is not None and len(train_ds) > max_train_samples:
        train_ds = train_ds.shuffle(seed=seed).select(range(max_train_samples))
    if max_eval_samples is not None and len(val_ds) > max_eval_samples:
        val_ds = val_ds.shuffle(seed=seed).select(range(max_eval_samples))

    tokenizer = AutoTokenizer.from_pretrained(pretrained_model_id)

    def _tokenize(batch: dict[str, Any]) -> dict[str, Any]:
        encoded = tokenizer(batch["text"], truncation=True, max_length=max_length)
        encoded["labels"] = [list(map(float, vec)) for vec in batch["labels"]]
        return encoded

    train_tok = train_ds.map(_tokenize, batched=True, remove_columns=["text"])
    val_tok = val_ds.map(_tokenize, batched=True, remove_columns=["text"])

    id2label = {idx: label for idx, label in enumerate(EKMAN_LABELS)}
    label2id = {label: idx for idx, label in enumerate(EKMAN_LABELS)}

    model = AutoModelForSequenceClassification.from_pretrained(
        pretrained_model_id,
        num_labels=len(EKMAN_LABELS),
        id2label=id2label,
        label2id=label2id,
        problem_type="multi_label_classification",
    )

    training_args = TrainingArguments(
        output_dir=str(output_dir / "checkpoints"),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size * 2,
        learning_rate=learning_rate,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        logging_steps=50,
        save_total_limit=1,
        report_to="none",
        use_cpu=not torch.cuda.is_available(),
    )

    pos_weight = _compute_pos_weights(train_tok, len(EKMAN_LABELS)) if use_pos_weight else None

    trainer = WeightedMultiLabelTrainer(
        model=model,
        args=training_args,
        train_dataset=train_tok,
        eval_dataset=val_tok,
        processing_class=tokenizer,
        data_collator=MultiLabelDataCollator(tokenizer=tokenizer),
        compute_metrics=compute_multilabel_metrics,
        pos_weight=pos_weight,
    )

    t0 = time.perf_counter()
    trainer.train()
    train_seconds = round(time.perf_counter() - t0, 2)

    eval_metrics = trainer.evaluate()
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    model_meta = {
        "model_family": model_family,
        "base_model": pretrained_model_id,
        "version": "1.0.0-goemotions-ekman",
        "taxonomy": list(EKMAN_LABELS),
        "epochs": epochs,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "max_length": max_length,
        "seed": seed,
        "train_samples": len(train_tok),
        "val_samples": len(val_tok),
        "use_pos_weight": use_pos_weight,
        "train_duration_seconds": train_seconds,
        "validation_metrics": eval_metrics,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
    }
    (output_dir / "model_metadata.json").write_text(
        json.dumps(model_meta, indent=2),
        encoding="utf-8",
    )
    return model_meta

