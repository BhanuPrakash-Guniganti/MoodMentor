# MoodMentor — AI-Powered Emotional Tone Analyzer & Well-Being Recommendation System

MoodMentor is an end-to-end NLP and machine learning platform that analyzes emotional signals in written text (journal entries, reflections, chat messages, emails, TXT/CSV uploads, and REST API payloads) and provides optional, non-diagnostic well-being suggestions.

> **Important Product Limitation:** MoodMentor is an emotional-tone analysis and well-being decision-support prototype. It is **not** a medical diagnostic system, mental-health assessment, therapist, or substitute for professional help. All predictions are uncertain statistical estimates.

---

## Key Features

- **Multi-Source Text Ingestion:** Direct text, UTF-8 `.txt` files, batch `.csv` files (configurable text column), and REST APIs with size/encoding checks and skipped-row validation reporting.
- **Meaning-Preserving NLP Preprocessing:** Unicode normalization, NLTK tokenization, negation-preserving stop-word filtering, and spaCy lemmatization (`en_core_web_sm`), keeping original text separate.
- **Baseline Sentiment Analysis:** NLTK VADER polarity scoring (`positive`, `negative`, `neutral`, `compound`).
- **Contextual Emotion Classification:** Unified interface (`predict_emotions(text, model_name)`) using our locally fine-tuned 7-class Ekman multi-label sigmoid **DistilBERT v2** checkpoint (`models/distilbert-goemotions-v2/`, CPU inference supported) alongside optional **BERT** (`bhadresh-savani/bert-base-uncased-emotion`, 6-class pretrained fallback; no local 7-class fine-tuned BERT checkpoint exists).
- **Curated Well-Being Recommendations & Support Tickets:** Transparent, rule-based suggestion catalog with low-confidence fallback, urgent distress safety escalation guidance, user preference filtering, recommendation accept/reject tracking, and user support-ticket submission (`POST/GET /feedback`) with Admin Console triage.
- **FastAPI Backend & PostgreSQL/SQLite Storage:** JWT authentication (`bcrypt` password hashing, token revocation on explicit logout, and persisted `token_version` invalidation on password change), strict per-user data isolation, consent-controlled raw-text storage (`STORE_ORIGINAL_TEXT=false` by default), SQLAlchemy ORM, and Alembic migrations (`0001_initial` -> `0002_admin_panel` -> `0003_user_token_version`).
- **Streamlit Analytics Dashboard & Admin Console:** User workspace (overview KPIs, interactive text/file analysis, recommendation feedback cards, support tickets, filterable history, emotional trend charts, CSV/PDF exports, privacy/password/account controls) plus a role-gated **Admin Console** (`Dashboard`, `User Management`, `Emotion Analytics`, `Recommendation Management`, `Feedback Management`, `AI Model Monitoring`, `Reports and Analytics`, `Security and System`, `Admin Profile`).
- **Installable Package & CLI:** `pip install -e ".[dev,training]"` exposes the `moodmentor` CLI (`Typer` + `Rich`), including `moodmentor analyze` and `moodmentor create-admin`.

---

## Quick Start

### 1. Create Environment & Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,training]"
python -c "import nltk; [nltk.download(p) for p in ('punkt_tab', 'punkt', 'stopwords', 'vader_lexicon')]"
python -m spacy download en_core_web_sm
```

### 2. Configure `.env` and Database

```powershell
Copy-Item .env.example .env
# Start PostgreSQL (e.g. via Docker Compose)
docker compose up -d postgres
# Apply database migrations
alembic upgrade head
```

*(If PostgreSQL is not installed locally, you can validate locally by setting `DATABASE_URL=sqlite:///./moodmentor_demo.db` in `.env` before running `alembic upgrade head`. For Docker deployments, ensure `./models` is mounted into `/app/models` so `models/distilbert-goemotions-v2/` is accessible inside containers.)*

```powershell
# Optional: provision an administrator account after migrations complete
moodmentor create-admin
```

### 3. Run the FastAPI Backend & Streamlit Dashboard

Terminal 1 (API + Swagger docs at `http://127.0.0.1:8000/docs`):
```bash
uvicorn moodmentor.api.main:app --reload
```

Terminal 2 (Dashboard at `http://127.0.0.1:8501`):
```bash
streamlit run src/moodmentor/dashboard/app.py
```

### 4. CLI Usage Examples

```bash
moodmentor --help
moodmentor analyze --text "I feel stressed about my work."
moodmentor analyze --file sample_data/sample_entries.txt
moodmentor analyze --csv sample_data/sample_entries.csv
moodmentor analyze --file sample_data/sample_entries.csv --output results.csv
```

### 5. Run Tests & Benchmarks

```bash
pytest
python scripts/benchmark.py --entries 500 --batch-size 32 --model distilbert
python -m training.evaluate --max-samples 500
```

---

## Measured Evaluation & Benchmark Snapshot

- **Tests:** 49 automated tests across unit, API, Admin RBAC/security, password-change JWT invalidation, CLI, Streamlit `AppTest` (User + Admin), and end-to-end suites (`pytest -q`).
- **500-entry batch pipeline (`distilbert`, CPU, batch size 32):** `8.62s` (`58.01 entries/sec`).
- **Single-request API `/analyze` latency (SQLite test DB):** `p50 = 55.06 ms`, `p95 = 60.16 ms`.
- **SemEval-2018 Binary Polarity (`n=500`):** DistilBERT `83.80%`, BERT `83.20%`, VADER `81.20%`.
- **Held-out ISEAR Cross-Domain (`n=402`):** BERT `68.66%` accuracy (`0.6899` macro F1), DistilBERT `64.93%` accuracy (`0.6520` macro F1).
- **GoEmotions 7-Class Ekman (`n=500` test):** Off-the-shelf 6-class DistilBERT `0.3346` macro F1 (`0.4395` micro F1); class-weighted 2,500-sample CPU fine-tuning (`distilbert-goemotions-v2`) `0.4830` macro F1 (`0.5763` micro F1).

### Model & Deployment Limitations

- **DistilBERT v2 vs BERT:** `models/distilbert-goemotions-v2/` is the validated local 7-class Ekman multi-label sigmoid model (CPU inference supported; CUDA unavailable on the development machine). No local 7-class fine-tuned BERT checkpoint exists; `bert` uses pretrained 6-class `bhadresh-savani/bert-base-uncased-emotion`.
- **Docker & PostgreSQL:** Application runtime, Alembic migrations (`0003_user_token_version`), and PostgreSQL DDL compilation are verified; live Docker image builds and live PostgreSQL server integration have not been executed on this workstation.

Full audit findings, evaluation details, and limitations are documented in [FINAL_AUDIT_REPORT.md](FINAL_AUDIT_REPORT.md), [docs/model_card.md](docs/model_card.md), and [docs/limitations.md](docs/limitations.md).

### Troubleshooting

- **Missing local model error (`ModelUnavailableError`):** Ensure `MODEL_PATH` points to `models/` containing `distilbert-goemotions-v2/` with `config.json`, `model.safetensors`, and tokenizer files. MoodMentor intentionally refuses to silently substitute a 6-class fallback when 7-class DistilBERT v2 is expected.
- **Database schema out of date:** Run `alembic upgrade head` before `moodmentor create-admin` or starting the API.
- **Session invalidated after password change:** Updating a password increments `users.token_version`, immediately invalidating prior JWTs; sign in again with the new password.

---

## Documentation

- [Installation & Environment Guide](docs/installation.md)
- [User Guide](docs/user_guide.md)
- [Admin Setup & Bootstrap Guide](docs/admin_setup.md)
- [Admin Panel Guide](docs/admin_guide.md)
- [Demo Walkthrough (18 Scenarios)](docs/demo_guide.md)
- [API Reference](docs/api_reference.md)
- [Architecture Overview](docs/architecture.md)
- [Deployment Guide](docs/deployment.md)
- [Model Card & Evaluation Results](docs/model_card.md)
- [Known Limitations, Privacy & Responsible Use](docs/limitations.md)
- [Admin Implementation Report](ADMIN_IMPLEMENTATION_REPORT.md)
