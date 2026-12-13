# MoodMentor Implementation Plan

## 1. Purpose and Scope

MoodMentor is an AI-powered emotional-tone analysis and well-being decision-support prototype. It analyzes written text (journal entries, reflections, chat messages, emails, TXT/CSV uploads, and API payloads) using an NLP preprocessing pipeline, VADER baseline sentiment analysis, and BERT/DistilBERT contextual multi-label emotion classification, then generates optional, non-diagnostic well-being recommendations and tracks permitted history in PostgreSQL with a FastAPI backend, Streamlit dashboard, and Typer CLI.

**Important Product Limitation:** MoodMentor is NOT a medical diagnostic system, mental-health assessment, therapist, or replacement for professional help. All sentiment/emotion outputs are uncertain estimates.

---

## 2. Workspace Inspection Findings (Initial State)

- Workspace `MoodMentor` started empty (no pre-existing source files or git history).
- System Python: `3.11.9` with `fastapi`, `uvicorn`, `streamlit`, `pandas`, `numpy`, `scikit-learn`, `pydantic`, `pydantic-settings`, `bcrypt`, `python-jose`, `passlib`, `httpx`, `pytest` already installed globally.
- Missing dependencies to install in isolated `.venv`: `nltk`, `spacy` (+ `en_core_web_sm`), `torch`, `transformers`, `datasets`, `accelerate`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `typer`, `reportlab`, `plotly` / `altair`, `slowapi` (or custom rate limiting).
- PostgreSQL server and Docker are not pre-installed or currently active on port 5432 in the inspected shell; PostgreSQL setup will be verified/configured with Docker Compose, local PostgreSQL installation instructions, and SQLAlchemy connection handling (plus SQLite fallback only for isolated unit tests if explicitly configured for testing, while targeting PostgreSQL as the primary production/integration database).

---

## 3. Milestone Execution Plan

### Milestone 1 — Foundation, Text Ingestion, Preprocessing & VADER Sentiment
- Initialize `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `LICENSE`, and `src/moodmentor/` package layout.
- Implement `config.py` (Pydantic Settings, env validation) and `exceptions.py` (typed domain exceptions + safe logging).
- Implement `ingestion/`: `validation.py`, `text_input.py`, `file_upload.py` supporting raw text, TXT files, and CSV batch uploads with stable entry IDs, file size/encoding checks, custom column selection, and skipped-row reporting.
- Implement `preprocessing/`: `cleaner.py`, `tokenizer.py`, `stopwords.py`, `lemmatizer.py` providing `preprocess_text(text: str) -> PreprocessingResult` while preserving original text separately, handling missing spaCy models gracefully, and preserving negation/punctuation where needed.
- Implement `sentiment/`: `vader_analyzer.py`, `sentiment_service.py` returning positive/negative/neutral/compound scores and polarity label using standard VADER thresholds (`>= 0.05` positive, `<= -0.05` negative, else neutral).
- Build M1 Streamlit interface (upgraded iteratively through M3/M4) and comprehensive unit tests.

### Milestone 2 — Deep Emotion Classification & Validation (BERT & DistilBERT)
- Prepare datasets in `training/data_preparation.py`:
  - **GoEmotions**: Multi-label emotion classification (using canonical GoEmotions labels or a documented, dataset-faithful emotion mapping with >= 6 emotions; zero leakage across train/val/test splits).
  - **SemEval-2018 Task 1**: Polarity binary evaluation subset (documented split/source).
  - **ISEAR**: Held-out generalization evaluation (never mixed into training data).
  - Explicitly document sources, licenses, and access status; if any dataset/model download is blocked in the environment, report honestly without fabricating metrics.
- Implement `emotion/`:
  - `model_loader.py`: Config-driven HuggingFace/local checkpoint loading with graceful fallback & clear error reporting when weights are unavailable.
  - `bert_classifier.py` & `distilbert_classifier.py`: Unified interface `predict_emotions(text: str, model_name: str) -> EmotionResult`.
  - `intensity.py`: Non-clinical heuristic intensity estimation derived separately from model probability/logit distribution and VADER magnitude, clearly documented as non-clinical.
  - `emotion_service.py`: Coordinates VADER + Transformer predictions, low-confidence handling, and batch inference.
- Implement reproducible training & evaluation scripts (`training/train_bert.py`, `training/train_distilbert.py`, `training/evaluate.py`) with real measured metrics (macro F1, precision, recall, per-class metrics, latency, model size, confusion/error analysis).

### Milestone 3 — Recommendations, PostgreSQL Database, Auth & FastAPI + Dashboard
- Implement `recommendations/`:
  - `recommendation_catalog.py`: Curated, safe, non-diagnostic well-being suggestions (breathing, journaling, mindfulness, breaks, gentle movement, social connection, crisis/human support guidance).
  - `recommendation_rules.py` & `recommendation_engine.py`: Transparent rule-based mapping using predicted emotions, confidence, sentiment, intensity, preferences, and feedback history, with neutral fallback for low-confidence predictions and safety escalation guidance for severe distress signals.
- Implement `database/`:
  - `connection.py`: SQLAlchemy engine/session management for PostgreSQL (`psycopg`).
  - `models.py`: `User`, `JournalEntry`, `EmotionLog`, `Recommendation`, `RecommendationFeedback` with foreign keys, indexes, and cascading deletes.
  - `repositories.py`: Clean repository layer enforcing user-scoped authorization and consent-aware storage (`store_original_text`).
  - `migrations/`: Alembic environment and initial migration.
- Implement `authentication/`:
  - `security.py`: `bcrypt` password hashing/verification.
  - `jwt_handler.py`: HS256 JWT creation/decoding with expiry.
  - `auth_service.py`: Registration, login, current-user resolution, and account deletion.
- Implement `api/`:
  - `main.py`, `dependencies.py`, and routes (`health.py`, `auth.py`, `analyze.py`, `recommend.py`, `history.py`).
  - Rate limiting, strict Pydantic schemas, safe error handlers, no private text in logs.
- Connect full Streamlit analytics dashboard (`dashboard/app.py` + pages/components): Auth, Analyze, Recommendations (accept/reject), History (search/date filters/delete), Emotional Trends, Feedback stats, Settings & Privacy controls.

### Milestone 4 — Packaging, CLI, Exports, Benchmarks, E2E Tests & Docs
- Finalize `pyproject.toml` editable/wheel installation and `moodmentor` console script (`cli/main.py` using Typer).
- Implement `reports/csv_export.py` and `reports/pdf_export.py` (using `reportlab` or `fpdf2`).
- Implement `scripts/benchmark.py` measuring preprocessing, VADER, transformer, API, and 500-entry batch throughput.
- Complete unit, API, integration, security/auth, and end-to-end test suites in `tests/`.
- Complete all documentation in `README.md` and `docs/`.
- Run full verification pass and document actual measured results.

