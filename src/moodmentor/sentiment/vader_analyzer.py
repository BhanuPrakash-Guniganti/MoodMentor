"""NLTK VADER baseline sentiment analyzer."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from pydantic import BaseModel

from moodmentor.exceptions import PreprocessingError

SentimentLabel = Literal["positive", "negative", "neutral"]

_VADER_LOCK = Lock()
_VADER_ANALYZER: Any = None


class VaderScores(BaseModel):
    """Raw VADER polarity score breakdown."""

    positive: float
    negative: float
    neutral: float
    compound: float


class VaderResult(BaseModel):
    """Structured VADER sentiment classification output."""

    sentiment: SentimentLabel
    scores: VaderScores


def is_vader_available() -> bool:
    """Check VADER lexicon availability without eagerly importing NLTK if unloaded."""
    if _VADER_ANALYZER is not None:
        return True
    if importlib.util.find_spec("nltk") is None:
        return False
    if "nltk" in sys.modules:
        nltk_mod = sys.modules["nltk"]
        for res in ("sentiment/vader_lexicon.zip", "sentiment/vader_lexicon"):
            try:
                nltk_mod.data.find(res)
                return True
            except LookupError:
                continue
        return False

    search_dirs: list[Path] = []
    env_dir = os.environ.get("NLTK_DATA")
    if env_dir:
        search_dirs.extend(Path(p) for p in env_dir.split(os.pathsep) if p)
    search_dirs.extend(
        [
            Path.home() / "nltk_data",
            Path(os.environ.get("APPDATA", "")) / "nltk_data",
            Path(sys.prefix) / "nltk_data",
            Path(sys.prefix) / "share" / "nltk_data",
            Path(sys.prefix) / "lib" / "nltk_data",
            Path("C:/nltk_data"),
            Path("/usr/share/nltk_data"),
            Path("/usr/local/share/nltk_data"),
        ]
    )
    for base in search_dirs:
        if not str(base):
            continue
        if (base / "sentiment" / "vader_lexicon.zip").is_file() or (
            base / "sentiment" / "vader_lexicon"
        ).is_dir():
            return True
    return False


def get_vader_analyzer() -> Any:
    """Thread-safely load and cache NLTK VADER SentimentIntensityAnalyzer."""
    global _VADER_ANALYZER
    if _VADER_ANALYZER is not None:
        return _VADER_ANALYZER
    with _VADER_LOCK:
        if _VADER_ANALYZER is not None:
            return _VADER_ANALYZER
        import nltk
        from nltk.sentiment.vader import SentimentIntensityAnalyzer

        try:
            nltk.data.find("sentiment/vader_lexicon.zip")
        except LookupError:
            try:
                nltk.data.find("sentiment/vader_lexicon")
            except LookupError as exc:
                raise PreprocessingError(
                    "NLTK VADER lexicon is missing. "
                    "Run: python -c \"import nltk; nltk.download('vader_lexicon')\"",
                    code="nltk_resource_missing",
                ) from exc
        _VADER_ANALYZER = SentimentIntensityAnalyzer()
        return _VADER_ANALYZER


def classify_vader_compound(compound: float) -> SentimentLabel:
    """Apply standard VADER compound thresholds (>= 0.05 positive, <= -0.05 negative)."""
    if compound >= 0.05:
        return "positive"
    if compound <= -0.05:
        return "negative"
    return "neutral"


def analyze_vader_sentiment(text: str) -> VaderResult:
    """Compute VADER sentiment scores on raw/cleaned text preserving punctuation and casing."""
    analyzer = get_vader_analyzer()
    raw_scores = analyzer.polarity_scores(text)
    compound = round(float(raw_scores["compound"]), 4)
    label = classify_vader_compound(compound)
    return VaderResult(
        sentiment=label,
        scores=VaderScores(
            positive=round(float(raw_scores["pos"]), 4),
            negative=round(float(raw_scores["neg"]), 4),
            neutral=round(float(raw_scores["neu"]), 4),
            compound=compound,
        ),
    )

