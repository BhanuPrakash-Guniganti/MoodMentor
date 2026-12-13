"""Text normalization and cleaning utilities preserving meaning and punctuation."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


class PreprocessingConfig(BaseModel):
    """Configuration options controlling NLP text preprocessing."""

    lowercase_tokens: bool = True
    strip_urls: bool = False
    remove_stopwords: bool = True
    preserve_negations: bool = True
    remove_punctuation_tokens: bool = True
    lemmatize: bool = True
    spacy_model: str = "en_core_web_sm"


def clean_text(text: str, *, strip_urls: bool = False) -> str:
    """Normalize Unicode and collapse extraneous whitespace without removing punctuation or negation."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _CONTROL_CHAR_RE.sub(" ", normalized)
    if strip_urls:
        normalized = _URL_RE.sub(" ", normalized)
    return _WHITESPACE_RE.sub(" ", normalized).strip()

