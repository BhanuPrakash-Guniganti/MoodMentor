"""CSV report export utilities for MoodMentor analysis results."""

from __future__ import annotations

import csv
import io
from typing import Any


def _sanitize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection characters in free-text cells."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def export_analyses_to_csv(rows: list[dict[str, Any]]) -> bytes:
    """Serialize analysis history or batch results into UTF-8 CSV bytes."""
    output = io.StringIO()
    fieldnames = [
        "analysis_id",
        "created_at",
        "source_type",
        "sentiment_label",
        "positive_score",
        "negative_score",
        "neutral_score",
        "compound_score",
        "primary_emotion",
        "predicted_emotions",
        "intensity_level",
        "intensity_score",
        "is_low_confidence",
        "model_name",
        "model_version",
        "text_preview",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for row in rows:
        sentiment = row.get("sentiment") or {}
        emotions = row.get("emotions") or []
        emotion_str = "; ".join(
            f"{e.get('label')}:{float(e.get('confidence', 0.0)):.3f}" for e in emotions
        )
        primary = emotions[0].get("label") if emotions else ""
        intensity = row.get("intensity") or {}
        model_info = row.get("model") or {}
        raw_text = row.get("text_preview") or ""
        preview = _sanitize_csv_cell(raw_text[:120].replace("\n", " ").strip())

        writer.writerow(
            {
                "analysis_id": row.get("analysis_id", ""),
                "created_at": row.get("created_at", ""),
                "source_type": row.get("source_type", ""),
                "sentiment_label": sentiment.get("label", row.get("sentiment_label", "")),
                "positive_score": sentiment.get("positive", row.get("positive_score", "")),
                "negative_score": sentiment.get("negative", row.get("negative_score", "")),
                "neutral_score": sentiment.get("neutral", row.get("neutral_score", "")),
                "compound_score": sentiment.get("compound", row.get("compound_score", "")),
                "primary_emotion": primary,
                "predicted_emotions": emotion_str,
                "intensity_level": intensity.get("level", ""),
                "intensity_score": intensity.get("score", ""),
                "is_low_confidence": row.get("is_low_confidence", False),
                "model_name": model_info.get("name", row.get("model_name", "")),
                "model_version": model_info.get("version", row.get("model_version", "")),
                "text_preview": preview,
            }
        )

    return output.getvalue().encode("utf-8-sig")

