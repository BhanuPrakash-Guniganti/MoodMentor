"""Unified NLP preprocessing pipeline for MoodMentor."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from moodmentor.config import get_settings
from moodmentor.ingestion.validation import validate_raw_text
from moodmentor.preprocessing.cleaner import PreprocessingConfig, clean_text
from moodmentor.preprocessing.lemmatizer import lemmatize_tokens
from moodmentor.preprocessing.stopwords import filter_stopwords
from moodmentor.preprocessing.tokenizer import tokenize_text


class PreprocessingResult(BaseModel):
    """Structured output of the NLP preprocessing pipeline."""

    original_text: str
    cleaned_text: str
    tokens: list[str] = Field(default_factory=list)
    filtered_tokens: list[str] = Field(default_factory=list)
    lemmas: list[str] = Field(default_factory=list)
    lemmatized_text: str = ""
    status: str = "success"
    metadata: dict[str, Any] = Field(default_factory=dict)


def preprocess_text(
    text: str,
    config: PreprocessingConfig | None = None,
) -> PreprocessingResult:
    """Validate, clean, tokenize, filter stop-words, and lemmatize text.

    Preserves the original text unmodified (outside validation trimming) so downstream
    sentiment and transformer models retain punctuation, casing, and negation cues.
    """
    validated = validate_raw_text(text)
    cfg = config or PreprocessingConfig(spacy_model=get_settings().spacy_model)

    cleaned = clean_text(validated, strip_urls=cfg.strip_urls)
    tokens = tokenize_text(cleaned, lowercase=cfg.lowercase_tokens)
    filtered_tokens = filter_stopwords(
        tokens,
        remove_stopwords=cfg.remove_stopwords,
        preserve_negations=cfg.preserve_negations,
        remove_punctuation=cfg.remove_punctuation_tokens,
    )

    if cfg.lemmatize:
        lemmas = lemmatize_tokens(
            filtered_tokens,
            model_name=cfg.spacy_model,
            lowercase=cfg.lowercase_tokens,
        )
    else:
        lemmas = list(filtered_tokens)

    return PreprocessingResult(
        original_text=validated,
        cleaned_text=cleaned,
        tokens=tokens,
        filtered_tokens=filtered_tokens,
        lemmas=lemmas,
        lemmatized_text=" ".join(lemmas),
        status="success",
        metadata={
            "token_count": len(tokens),
            "filtered_token_count": len(filtered_tokens),
            "lemma_count": len(lemmas),
            "lemmatizer": cfg.spacy_model if cfg.lemmatize else "disabled",
            "preserve_negations": cfg.preserve_negations,
        },
    )


__all__ = [
    "PreprocessingConfig",
    "PreprocessingResult",
    "clean_text",
    "filter_stopwords",
    "lemmatize_tokens",
    "preprocess_text",
    "tokenize_text",
]

