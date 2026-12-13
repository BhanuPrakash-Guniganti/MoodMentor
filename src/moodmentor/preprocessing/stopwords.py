"""NLTK stop-word filtering that preserves negations and emotional modifiers."""

from __future__ import annotations

import string
from functools import lru_cache

from moodmentor.exceptions import PreprocessingError

# Words that flip or intensify emotional polarity must not be stripped.
NEGATION_AND_MODIFIER_WHITELIST: frozenset[str] = frozenset(
    {
        "no",
        "nor",
        "not",
        "n't",
        "never",
        "neither",
        "none",
        "nothing",
        "nowhere",
        "hardly",
        "barely",
        "scarcely",
        "without",
        "don't",
        "doesn't",
        "didn't",
        "won't",
        "wouldn't",
        "couldn't",
        "shouldn't",
        "can't",
        "cannot",
        "isn't",
        "aren't",
        "wasn't",
        "weren't",
        "haven't",
        "hasn't",
        "hadn't",
        "mustn't",
        "needn't",
        "shan't",
        "mightn't",
        "but",
        "however",
        "very",
        "too",
        "more",
        "most",
        "less",
        "only",
    }
)

_PUNCTUATION_SET = set(string.punctuation) | {"...", "``", "''", "—", "–"}


@lru_cache(maxsize=2)
def get_stopword_set(*, preserve_negations: bool = True) -> frozenset[str]:
    """Load and cache NLTK English stop-words while optionally preserving negations."""
    import nltk
    from nltk.corpus import stopwords

    try:
        nltk.data.find("corpora/stopwords")
    except LookupError as exc:
        raise PreprocessingError(
            "NLTK stopwords corpus is missing. "
            "Run: python -c \"import nltk; nltk.download('stopwords')\"",
            code="nltk_resource_missing",
        ) from exc

    words = {w.lower() for w in stopwords.words("english")}
    if preserve_negations:
        words -= NEGATION_AND_MODIFIER_WHITELIST
    return frozenset(words)


def filter_stopwords(
    tokens: list[str],
    *,
    remove_stopwords: bool = True,
    preserve_negations: bool = True,
    remove_punctuation: bool = True,
) -> list[str]:
    """Filter stop-words and standalone punctuation tokens while preserving meaning."""
    stop_set = get_stopword_set(preserve_negations=preserve_negations) if remove_stopwords else set()
    filtered: list[str] = []
    for token in tokens:
        lowered = token.lower()
        if remove_punctuation and all(ch in _PUNCTUATION_SET for ch in token):
            continue
        if remove_stopwords and lowered in stop_set:
            continue
        filtered.append(token)
    return filtered

