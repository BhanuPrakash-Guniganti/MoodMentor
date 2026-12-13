# MoodMentor Final Technical Audit Report

## 1. Audit Date

2026-12-11

---

## 2. Features Independently Verified

Every subsystem in `C:\Users\HP\OneDrive\Desktop\MoodMentor` was inspected in source code and independently verified during this audit:

- **Ingestion & Preprocessing (`src/moodmentor/ingestion/`, `src/moodmentor/preprocessing/`):** Direct text, UTF-8 `.txt`, and `.csv` batch ingestion with size/encoding validation, deterministic UUIDv5 entry IDs, skipped-row error reporting, NLTK tokenization (`punkt_tab`), negation-preserving stop-word filtering, and spaCy (`en_core_web_sm`) lemmatization while preserving original text separately.
- **Baseline Sentiment (`src/moodmentor/sentiment/`):** NLTK VADER polarity scoring (`positive`, `negative`, `neutral`, `compound`) and standard threshold classification (`>= 0.05` positive, `<= -0.05` negative, else neutral).
- **Emotion Classification & Intensity (`src/moodmentor/emotion/`):** Unified `predict_emotions(text, model_name)` and batched `predict_emotions_batch(...)` supporting `distilbert` and `bert`, multi-label sigmoid and single-label softmax inference, low-confidence flagging, uncertainty notices, and separate non-clinical `IntensityEstimate`.
- **Recommendations (`src/moodmentor/recommendations/`):** Curated non-diagnostic catalog across 10 well-being categories, low-confidence neutral fallback, preference and feedback ranking adjustments, and in-memory urgent distress escalation guidance.
- **FastAPI Backend (`src/moodmentor/api/`):** Startup (`create_app`), `/health`, `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`, `/auth/preferences`, `/account`, `/analyze`, `/analyze/upload`, `/recommend`, `/recommend/summary`, `/recommend/{recommendation_id}/feedback`, `/history`, `/history/trends`, `/history/export/csv`, `/history/export/pdf`, and `DELETE /history/{analysis_id}`.
- **CLI (`src/moodmentor/cli/main.py`):** Verified `moodmentor --help`, `moodmentor version` (`MoodMentor v0.1.0`), `moodmentor analyze --text "I feel stressed about my work."` (live DistilBERT + VADER + suggestions), `--file`, `--csv`, `--output` (CSV/PDF), and nonzero exit codes on invalid input.
- **Streamlit UI (`src/moodmentor/dashboard/app.py`):** Verified all unauthenticated (`Log In`, `Create Account`, `Offline M1 Baseline Preview`) and authenticated pages (`Main Dashboard`, `Text Analysis`, `Recommendations`, `Analysis History`, `Emotional Trends`, `Feedback Analytics`, `Settings & Privacy`), recommendation Accept/Reject buttons, and CSV/PDF export preparation via Streamlit `AppTest` wired to FastAPI `TestClient`. Live FastAPI (`127.0.0.1:8000/health`, `/docs`) and Streamlit (`127.0.0.1:8501`) HTTP `200` startup were previously verified; live Chrome DevTools screenshot capture could not run because Chrome remote debugging was unavailable on the host.
- **Linting:** `ruff check src tests training scripts` passed with 0 errors (`All checks passed!`).

---

## 3. Test Results

Command executed after final code/test edits: `.\.venv\Scripts\pytest.exe -v`

- **Result:** **37 passed in 40.36s** (0 failed, 0 skipped).
- **Suite breakdown:**
  - `tests/api/test_api_analysis_recommend_history.py` — 5 passed (including CSV formula sanitization, PDF XML email escaping, and HTTP `503` handling for unavailable DB / unavailable model).
  - `tests/api/test_api_auth_and_security.py` — 5 passed (including duplicate registration `409`, wrong credentials `401`, expired JWT `401`, revoked logout JWT `401`, cross-user history/recommendation/feedback isolation `404`, cascading account deletion, and explicit opt-out privacy protection against `STORE_ORIGINAL_TEXT=true`).
  - `tests/end_to_end/test_e2e_journey.py` — 1 passed (full live-model E2E journey + malformed CSV + sliding-window rate limiter `429`).
  - `tests/integration/test_cli.py` — 3 passed.
  - `tests/integration/test_dashboard.py` — 2 passed (login/M1 preview + all 7 authenticated Streamlit pages + exports).
  - `tests/unit/test_m1_ingestion_and_preprocessing.py` — 12 passed.
  - `tests/unit/test_m2_emotion_and_intensity.py` — 5 passed.
  - `tests/unit/test_m3_recommendations.py` — 4 passed.

---

## 4. Database Verification Results

- **PostgreSQL & Docker availability on host:** Checked via `Get-Command docker, psql` and `Test-Path "C:\Program Files\PostgreSQL"`. Neither Docker nor PostgreSQL server is installed on this host (`False`).
- **Configuration & Migrations verified:**
  - `config.py` and `.env.example` preserve `postgresql+psycopg://...` as the primary production database configuration.
  - `alembic upgrade head` (`20261211_0001_initial_schema.py`) executed cleanly against SQLite (`0001_initial`) and matches `src/moodmentor/database/models.py` (`users`, `journal_entries`, `emotion_logs`, `recommendations`, `recommendation_feedback`, foreign keys with `ON DELETE CASCADE`, and indexes including `ix_emotion_logs_user_created`).
  - Foreign-key cascade deletion, user-scoped query isolation, transaction rollback on error, and `503 database_unavailable` health/API error handling were verified in automated tests against SQLite.
- **Not verified in target environment:** Live PostgreSQL server connectivity and `docker compose up -d postgres` execution could not be tested on this machine due to missing PostgreSQL/Docker installations.

---

## 5. Model Evaluation Results

Original baseline evaluation (`models/evaluation_report.json`) was preserved untouched, and an improved class-weighted CPU fine-tuning experiment (`models/distilbert-goemotions-v2/` + `models/evaluation_report_v2.json`) was added and evaluated.

### Label & Architecture Audit
- The default Hugging Face checkpoints (`bhadresh-savani/distilbert-base-uncased-emotion` and `bhadresh-savani/bert-base-uncased-emotion`) are **6-class single-label** models (`sadness`, `joy`, `love`, `anger`, `fear`, `surprise`, `softmax`) trained on `dair-ai/emotion`.
- They are **not** calibrated 7-class GoEmotions Ekman models (`anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`): they lack `disgust` and `neutral`, causing GoEmotions neutral comments to trigger false-positive emotion predictions and depressing baseline macro F1 (`0.3346` DistilBERT, `0.3286` BERT).

### Measured Metrics (Windows, Python 3.11.9, `PyTorch 2.15.0+cpu`)

| Model / Experiment | Dataset & Split | Macro F1 | Micro F1 | Accuracy | Latency (ms/entry) | Source Report |
|---|---|---:|---:|---:|---:|---|
| DistilBERT (`bhadresh-savani/...`, 6-class) | GoEmotions test (`n=500`, 5 overlapping labels) | 0.3346 | 0.4395 | 0.3280 (exact) | 17.69 ms | `models/evaluation_report.json` |
| BERT (`bhadresh-savani/...`, 6-class) | GoEmotions test (`n=500`, 5 overlapping labels) | 0.3286 | 0.4526 | 0.3320 (exact) | 33.75 ms | `models/evaluation_report.json` |
| DistilBERT Pilot v1 (`1,000` train, unweighted, 2 ep) | GoEmotions val (`n=300`, 7 Ekman labels) | 0.1644 | 0.4519 | 0.4100 (exact) | — | `models/distilbert-goemotions-pilot/model_metadata.json` |
| **DistilBERT v2 (`2,500` train, `--use-pos-weight`, 3 ep)** | GoEmotions val (`n=500`, 7 Ekman labels) | **0.4892** | **0.5780** | 0.3040 (exact) | — | `models/distilbert-goemotions-v2/model_metadata.json` |
| **DistilBERT v2 (`2,500` train, `--use-pos-weight`, 3 ep)** | GoEmotions test (`n=500`, all 7 Ekman labels) | **0.4830** | **0.5763** | 0.2700 (exact) | 24.20 ms | `models/evaluation_report_v2.json` |
| NLTK VADER | SemEval-2018 Binary (`n=500`) | 0.8119 | — | 81.20% | < 0.2 ms | `models/evaluation_report.json` |
| DistilBERT (`bhadresh-savani/...`) | SemEval-2018 Binary (`n=500`) | 0.8364 | — | 83.80% | 19.01 ms | `models/evaluation_report.json` |
| BERT (`bhadresh-savani/...`) | SemEval-2018 Binary (`n=500`) | 0.8307 | — | 83.20% | 38.57 ms | `models/evaluation_report.json` |
| DistilBERT (`bhadresh-savani/...`) | ISEAR held-out (`n=402`, 4 overlapping labels) | 0.6520 | 0.6550 | 64.93% | — | `models/evaluation_report.json` |
| BERT (`bhadresh-savani/...`) | ISEAR held-out (`n=402`, 4 overlapping labels) | 0.6899 | 0.6935 | 68.66% | — | `models/evaluation_report.json` |

- **Requirements for full fine-tuning (`82%` macro F1 target):** Run `python -m training.train_bert --use-pos-weight` and `python -m training.train_distilbert --use-pos-weight` on a CUDA GPU over all `43,410` GoEmotions training samples (`epochs=4–5`, tuned per-class probability thresholds around `0.45–0.55`).

---

## 6. Performance Benchmark Results

Saved in `models/benchmark_results.json` (`12 CPU cores`, `distilbert`, `batch_size=32`, `PyTorch 2.15.0+cpu`):

- **500-entry NLP + DistilBERT batch pipeline:** `8.6195s` total (`58.01 entries/sec`; target `< 120s` met).
  - Preprocessing (`NLTK` + `spaCy`): `3.7535s`
  - VADER sentiment: `0.0774s`
  - DistilBERT batch inference: `4.7885s`
  - RSS memory: `416.36 MB` before -> `863.96 MB` after.
- **Single-request API `/analyze` latency (25 requests, SQLite test DB):** `p50 = 55.06 ms`, `p95 = 60.16 ms`, `mean = 54.59 ms` (target `p95 < 500 ms` met in local single-process test setup).

---

## 7. Security Findings & Fixes Applied

During the security and privacy audit, four concrete issues were identified and resolved, plus one architectural deployment constraint documented:

1. **Fixed — Consent Override Risk (`src/moodmentor/api/routes/analyze.py`):** Removed `or settings.store_original_text` from `should_store_text` so an explicit user `consent_store_text=false` setting can never be overridden by `.env`. Verified by `test_store_original_text_env_does_not_override_user_opt_out`.
2. **Fixed — Wildcard CORS with Credentials (`src/moodmentor/config.py`, `src/moodmentor/api/main.py`):** Replaced `allow_origins=["*"]` with configurable `Settings.cors_origins` (defaulting to `["http://localhost:8501", "http://127.0.0.1:8501"]`) and automatically disabling `allow_credentials` if `"*"` is explicitly configured.
3. **Fixed — CSV Formula Injection (`src/moodmentor/reports/csv_export.py`):** Added `_sanitize_csv_cell` to prefix leading `=`, `+`, `-`, `@`, `\t`, `\r` characters with `'` in `text_preview`. Verified by `test_csv_formula_sanitization_and_pdf_email_xml_escape`.
4. **Fixed — ReportLab PDF XML Escaping (`src/moodmentor/reports/pdf_export.py`):** Escaped `user_email` via `xml.sax.saxutils.escape` before rendering inside ReportLab `Paragraph`. Verified by `test_csv_formula_sanitization_and_pdf_email_xml_escape`.
5. **Verified Already Sound:** `bcrypt` password hashing, HS256 JWT validation & expiry rejection, logout JTI blocklist revocation, strict user-scoped repository queries, `DELETE /history/{id}` and cascading `DELETE /account`, production `JWT_SECRET_KEY` startup validation, and log redaction (no journal text, passwords, or secrets logged).
6. **Documented Architectural Constraint:** `TOKEN_BLOCKLIST` and `SlidingWindowRateLimiter` reside in process memory; multi-worker production deployments require Redis/shared storage (`docs/limitations.md`, `docs/deployment.md`).

---

## 8. Remaining Limitations

- **Live PostgreSQL Server:** Not verified on a running PostgreSQL instance on this host (PostgreSQL and Docker are not installed locally).
- **GPU Model Fine-Tuning:** Full 43,410-sample GoEmotions training for BERT and DistilBERT was not run due to CPU-only hardware; current default inference uses 6-class pretrained models (`bhadresh-savani/*-emotion`) which omit `disgust` and `neutral`.
- **Browser Automation Screenshots:** Live Chrome screenshots were not captured because Chrome remote debugging was inactive on the host; UI behavior was verified via Streamlit `AppTest` + live HTTP instead.
- **Human Pilot Evaluation:** User satisfaction (`80%` target) and real-world acceptance (`75%` target) require a human pilot study post-deployment.
- **Non-Diagnostic Scope:** MoodMentor remains a statistical decision-support prototype and must not be used for clinical diagnosis or crisis intervention.

---

## 9. Exact Commands Needed for Deployment

```powershell
# 1. Clone / enter project and activate environment
cd C:\Users\HP\OneDrive\Desktop\MoodMentor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,training]"
python -c "import nltk; [nltk.download(p) for p in ('punkt_tab', 'punkt', 'stopwords', 'vader_lexicon')]"
python -m spacy download en_core_web_sm

# 2. Configure production environment variables
Copy-Item .env.example .env
# Edit .env:
#   APP_ENV=production
#   JWT_SECRET_KEY=<strong 32+ char random secret>
#   DATABASE_URL=postgresql+psycopg://moodmentor:<strong_password>@<host>:5432/moodmentor
#   STORE_ORIGINAL_TEXT=false
#   ENABLE_DEMO_MODE=false
#   CORS_ORIGINS=["https://your-dashboard-domain"]

# 3. Start PostgreSQL & run migrations (or full stack via Docker Compose)
docker compose up -d postgres
alembic upgrade head
python scripts/setup_database.py

# 4. Start API (single worker for in-memory rate limit/blocklist) and Dashboard
uvicorn moodmentor.api.main:app --host 0.0.0.0 --port 8000 --workers 1
streamlit run src/moodmentor/dashboard/app.py --server.address 0.0.0.0 --server.port 8501

# Or deploy full stack with Docker Compose:
docker compose up --build -d
```

---

## 10. Final Project Readiness Assessment

**Assessment: READY FOR DEMONSTRATION AND PROTOTYPE DEPLOYMENT (with documented hardware/infrastructure prerequisites for production scale).**

All core software engineering, NLP/ML pipeline, security, privacy, API, CLI, export, and dashboard components are implemented, integrated, linted (`ruff check`), and verified with **37/37 passing automated tests**. Before full production rollout, deploy with a live PostgreSQL instance (running `alembic upgrade head` against PostgreSQL), supply a strong `JWT_SECRET_KEY` with `APP_ENV=production`, and optionally complete full 43k-sample GoEmotions fine-tuning on GPU if 7-class Ekman inference (`neutral` + `disgust`) is desired as the default model.
