"""spaCy lemmatization utilities with clear missing-model error reporting."""

from __future__ import annotations

import importlib.util
import sys
from threading import Lock
from typing import Any

from moodmentor.exceptions import SpacyModelMissingError

_SPACY_LOCK = Lock()
_SPACY_CACHE: dict[str, Any] = {}


def is_spacy_model_available(model_name: str = "en_core_web_sm") -> bool:
    """Lightweight availability check without importing spaCy unless already loaded."""
    if model_name in _SPACY_CACHE:
        return True
    if "spacy" in sys.modules:
        spacy_mod = sys.modules["spacy"]
        try:
            return bool(spacy_mod.util.is_package(model_name))
        except Exception:
            return False
    return importlib.util.find_spec(model_name) is not None


def load_spacy_model(model_name: str = "en_core_web_sm") -> Any:
    """Thread-safely load and cache a spaCy model, raising a clear error if missing."""
    cached = _SPACY_CACHE.get(model_name)
    if cached is not None:
        return cached
    with _SPACY_LOCK:
        cached = _SPACY_CACHE.get(model_name)
        if cached is not None:
            return cached
        import spacy

        try:
            nlp = spacy.load(model_name, disable=["ner", "parser"])
        except OSError as exc:
            raise SpacyModelMissingError(model_name) from exc
        _SPACY_CACHE[model_name] = nlp
        return nlp


def lemmatize_tokens(
    tokens: list[str],
    *,
    model_name: str = "en_core_web_sm",
    lowercase: bool = True,
) -> list[str]:
    """Lemmatize a sequence of tokens using spaCy without altering negation semantics."""
    if not tokens:
        return []

    nlp = load_spacy_model(model_name)
    from spacy.tokens import Doc

    doc = Doc(nlp.vocab, words=tokens)
    for _, proc in nlp.pipeline:
        doc = proc(doc)

    lemmas: list[str] = []
    for token in doc:
        if token.text.lower() in {"n't", "not"}:
            lemmas.append("not")
            continue
        lemma = token.lemma_.strip()
        if not lemma or lemma == "-PRON-":
            lemma = token.text
        lemmas.append(lemma.lower() if lowercase else lemma)
    return lemmas

