# Installation & Environment Configuration Guide

## Prerequisites

- Python 3.10+ (tested on Python 3.11.9)
- PostgreSQL 15+ (local installation or Docker via `docker-compose.yml`)
- Git

## 1. Create and Activate a Virtual Environment

Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux / macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 2. Install MoodMentor

```bash
pip install --upgrade pip setuptools wheel
pip install -e ".[dev,training]"
```

- Use `pip install -e .` for runtime-only usage.
- Add `[dev]` for `pytest` and `ruff`.
- Add `[training]` for Hugging Face `datasets` and `accelerate` used by `training/`.

## 3. Download NLP Corpora and spaCy Language Model

```bash
python -c "import nltk; [nltk.download(p) for p in ('punkt_tab', 'punkt', 'stopwords', 'vader_lexicon')]"
python -m spacy download en_core_web_sm
```

## 4. Configure Environment Variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Update at least:
- `DATABASE_URL`: PostgreSQL SQLAlchemy connection URL (`postgresql+psycopg://user:password@localhost:5432/moodmentor`).
- `JWT_SECRET_KEY`: A strong random secret key (>= 32 characters in production).
- `STORE_ORIGINAL_TEXT`: Keep `false` unless you explicitly want raw text saved when users consent.

## 5. Initialize PostgreSQL and Run Migrations

If using Docker for PostgreSQL:
```bash
docker compose up -d postgres
```

Run Alembic migrations:
```bash
alembic upgrade head
```
Or run the helper script:
```bash
python scripts/setup_database.py
```

## 6. Verify Installation

```bash
pytest
moodmentor --help
```

