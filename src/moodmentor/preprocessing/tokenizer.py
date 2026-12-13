"""NLTK-based tokenization utilities."""

from __future__ import annotations

from moodmentor.exceptions import PreprocessingError

_TOKENIZER_VERIFIED = False


def ensure_nltk_tokenizer() -> None:
    """Verify that NLTK Punkt tokenizer data is available."""
    global _TOKENIZER_VERIFIED
    if _TOKENIZER_VERIFIED:
        return
    import nltk

    for resource in ("tokenizers/punkt_tab", "tokenizers/punkt"):
        try:
            nltk.data.find(resource)
            _TOKENIZER_VERIFIED = True
            return
        except LookupError:
            continue
    raise PreprocessingError(
        "NLTK Punkt tokenizer data is missing. "
        "Run: python -c \"import nltk; nltk.download('punkt_tab')\"",
        code="nltk_resource_missing",
    )


def tokenize_text(text: str, *, lowercase: bool = False) -> list[str]:
    """Tokenize cleaned text using NLTK word_tokenize."""
    ensure_nltk_tokenizer()
    import nltk

    tokens = nltk.word_tokenize(text)
    if lowercase:
        return [tok.lower() for tok in tokens]
    return tokens

