# Known Limitations, Privacy & Responsible Use

## 1. Non-Diagnostic Scope

MoodMentor is an educational and well-being decision-support prototype. It is **not** a medical device, psychological assessment, diagnostic instrument, or substitute for licensed mental-health professionals.

## 2. Prediction Uncertainty & Model Limitations

- **Probabilistic estimates:** Transformer emotion probabilities and VADER polarity scores reflect statistical patterns in training corpora and lexicons—they are never ground-truth facts about a user's inner state.
- **Context & sarcasm:** Short, ambiguous, figurative, or sarcastic text can cause misclassifications.
- **Cross-domain shift:** Models trained on Reddit comments (`GoEmotions`) or social media (`SemEval`) may behave differently on personal emails, clinical notes, or long-form journals.
- **Class imbalance:** Less frequent emotions (such as `disgust` or `fear` in GoEmotions) often exhibit lower recall than high-frequency classes (`joy`, `neutral`).
- **Intensity heuristic:** `IntensityEstimate` combines model output probabilities and VADER compound magnitude as a simple heuristic; it is **not** a clinically validated measure of emotional severity.

## 3. Privacy Safeguards

- Users explicitly control `consent_analytics` (history logging) and `consent_store_text` (retaining original text).
- When `consent_store_text=false`, `journal_entries.original_text` is stored as `NULL`.
- When `save_history=false`, analysis runs ephemerally in memory with zero database writes.
- Passwords are salted and hashed with `bcrypt`; never stored or logged in plain text.
- Application logs avoid printing user journal text or secrets.
- Users can delete individual history items (`DELETE /history/{id}`) or permanently erase their account and all cascaded data (`DELETE /account`).

## 4. Safety Escalation

MoodMentor checks submitted text in memory for explicit distress/self-harm phrases and surfaces non-diagnostic human-support resources (such as reaching out to a trusted person or helpline like 988). Automated keyword/model checks can miss nuanced distress and must never be relied upon as an emergency response system.

## 5. Model Taxonomy, Hardware & Deployment Limitations

- **Validated 7-class DistilBERT v2 vs 6-class BERT:** `models/distilbert-goemotions-v2/` is the validated local 7-class Ekman multi-label sigmoid model (`anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`). No verified local fine-tuned 7-class BERT checkpoint exists; the optional `bert` selector uses pretrained 6-class `bhadresh-savani/bert-base-uncased-emotion` (`sadness`, `joy`, `love`, `anger`, `fear`, `surprise`), which lacks `disgust` and `neutral`. Do not expect identical 7-class predictions from `distilbert` and `bert`.
- **Hardware availability:** CPU inference is supported and validated (`PyTorch CPU`); CUDA is not available on the validated development workstation.
- **Single-process auth blocklist & rate limiter:** `TOKEN_BLOCKLIST` (explicit logout revocation) and `SlidingWindowRateLimiter` store state in process memory (while password-change invalidation persists via `users.token_version` in the database). Multi-worker production deployments (`uvicorn --workers > 1`) should move logout revocation and rate limiting to Redis or a shared database table.
- **Docker & live PostgreSQL verification:** Application runtime and migrations (`0001_initial` -> `0002_admin_panel` -> `0003_user_token_version`) are validated end-to-end on SQLite and statically checked for PostgreSQL DDL; live Docker builds and a live PostgreSQL server instance were not executed on this machine.
- **Consent enforcement:** User-level `consent_store_text=false` is strictly enforced even if `STORE_ORIGINAL_TEXT=true` is set in `.env`.


