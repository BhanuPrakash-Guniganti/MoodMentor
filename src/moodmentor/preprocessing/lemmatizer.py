"""spaCy lemmatization utilities with clear missing-model error reporting."""

from __future__ import annotations

from functools import lru_cache

import spacy
from spacy.language import Language
from spacy.tokens import Doc

from moodmentor.exceptions import SpacyModelMissingError


@lru_cache(maxsize=4)
def load_spacy_model(model_name: str = "en_core_web_sm") -> Language:
    """Load and cache a spaCy model, raising a clear installation error if missing."""
    try:
        return spacy.load(model_name, disable=["ner", "parser"])
    except OSError as exc:
        raise SpacyModelMissingError(model_name) from exc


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

