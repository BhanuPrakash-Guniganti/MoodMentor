"""CLI script to fine-tune DistilBERT on GoEmotions (Ekman multi-label taxonomy)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from training.train_common import train_emotion_model


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune DistilBERT for MoodMentor emotion classification.")
    parser.add_argument("--pretrained-id", default="distilbert-base-uncased")
    parser.add_argument("--dataset-dir", type=Path, default=Path("datasets/prepared/goemotions"))
    parser.add_argument("--output-dir", type=Path, default=Path("models/distilbert-emotion"))
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-5)
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-train-samples", type=int, default=None)
    parser.add_argument("--max-eval-samples", type=int, default=None)
    parser.add_argument("--use-pos-weight", action="store_true")
    args = parser.parse_args()

    result = train_emotion_model(
        model_family="distilbert",
        pretrained_model_id=args.pretrained_id,
        dataset_dir=args.dataset_dir,
        output_dir=args.output_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
        max_length=args.max_length,
        seed=args.seed,
        max_train_samples=args.max_train_samples,
        max_eval_samples=args.max_eval_samples,
        use_pos_weight=args.use_pos_weight,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

