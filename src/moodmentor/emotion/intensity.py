"""Non-clinical emotional intensity estimation derived from model outputs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

IntensityLevel = Literal["low", "moderate", "high", "undetermined"]

INTENSITY_DISCLAIMER = (
    "Heuristic estimate derived from model output probabilities and sentiment magnitude. "
    "This is NOT a clinically validated measurement."
)


class IntensityEstimate(BaseModel):
    """Estimated emotional intensity kept strictly separate from prediction confidence."""

    level: IntensityLevel
    score: float
    method: str = "probability_entropy_and_vader_magnitude"
    disclaimer: str = INTENSITY_DISCLAIMER


def estimate_emotion_intensity(
    emotion_scores: dict[str, float],
    *,
    vader_compound: float | None = None,
    low_confidence_floor: float = 0.40,
) -> IntensityEstimate:
    """Compute a transparent, non-clinical heuristic intensity estimate.

    Combines peak non-neutral emotion score with optional VADER compound magnitude.
    If all emotion scores are below `low_confidence_floor`, returns `undetermined`.
    """
    non_neutral_scores = [
        score for label, score in emotion_scores.items() if label.lower() != "neutral"
    ]
    if not non_neutral_scores:
        return IntensityEstimate(
            level="low" if emotion_scores else "undetermined",
            score=0.0,
        )

    peak_emotion = max(non_neutral_scores)
    if peak_emotion < low_confidence_floor and (
        vader_compound is None or abs(vader_compound) < 0.25
    ):
        return IntensityEstimate(
            level="undetermined",
            score=round(float(peak_emotion), 4),
        )

    if vader_compound is not None:
        raw_score = 0.65 * peak_emotion + 0.35 * abs(float(vader_compound))
    else:
        raw_score = peak_emotion

    bounded = round(min(max(float(raw_score), 0.0), 1.0), 4)
    if bounded >= 0.72:
        level: IntensityLevel = "high"
    elif bounded >= 0.45:
        level = "moderate"
    else:
        level = "low"

    return IntensityEstimate(level=level, score=bounded)

