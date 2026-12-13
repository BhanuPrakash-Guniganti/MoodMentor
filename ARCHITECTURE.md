# MoodMentor System Architecture

## 1. High-Level Overview

MoodMentor follows a layered modular architecture separating presentation, REST API, authentication, NLP/ML inference, recommendation logic, report generation, and PostgreSQL persistence.

```text
+-------------------+       +-------------------+       +-------------------+
|  Streamlit UI     |       |   Typer CLI       |       |  External REST    |
|  (dashboard/)     |       |   (cli/main.py)   |       |  Clients          |
+---------+---------+       +---------+---------+       +---------+---------+
          |                           |                           |
          | HTTP/JSON (JWT)           | Direct Python / Service   | HTTP/JSON (JWT)
          v                           v                           v
+---------------------------------------------------------------------------+
|                         FastAPI Backend (api/)                            |
|   /health   /auth/*   /analyze   /recommend   /history   /account         |
+-------------------------------------+-------------------------------------+
                                      |
        +-----------------------------+-----------------------------+
        |                             |                             |
        v                             v                             v
+---------------+           +-------------------+         +-----------------+
| Auth & Crypto |           | Core NLP & ML     |         | Recommendations |
| (auth/)       |           | Pipeline          |         | Engine          |
| - bcrypt      |           | - ingestion/      |         | - catalog       |
| - PyJWT/JOSE  |           | - preprocessing/  |         | - rules         |
+-------+-------+           | - sentiment/VADER |         | - safety guards |
        |                   | - emotion/BERT    |         +--------+--------+
        |                   | - emotion/Distil  |                  |
        |                   +---------+---------+                  |
        |                             |                            |
        +-----------------------------+----------------------------+
                                      |
                                      v
+---------------------------------------------------------------------------+
|                   Persistence & Export Layer                              |
|  - database/ (SQLAlchemy + Alembic + PostgreSQL)                          |
|  - reports/ (CSV & PDF report generators)                                 |
+---------------------------------------------------------------------------+
```

## 2. Package Structure (`src/moodmentor/`)

| Module | Responsibility |
|---|---|
| `config.py` | Environment-driven `Settings` via `pydantic-settings`; validates secrets and runtime options. |
| `exceptions.py` | Domain exceptions (`ValidationError`, `AuthenticationError`, `ModelUnavailableError`, etc.) and safe logging helpers that redact personal text. |
| `ingestion/` | Text input validation, TXT parsing, CSV batch parsing, stable UUID generation, size/encoding limits. |
| `preprocessing/` | Normalization, NLTK tokenization, stop-word filtering, spaCy lemmatization, preserving raw text separately. |
| `sentiment/` | NLTK VADER sentiment scoring and polarity classification. |
| `emotion/` | HuggingFace BERT & DistilBERT loading, multi-label inference, confidence & non-clinical intensity estimation. |
| `recommendations/` | Curated non-diagnostic catalog, rule-based emotion-to-suggestion engine, low-confidence fallback, safety disclaimers. |
| `database/` | PostgreSQL SQLAlchemy ORM models, repository pattern with strict user scoping, Alembic migrations. |
| `authentication/` | `bcrypt` password hashing, JWT token issuing/verification, user account lifecycle. |
| `api/` | FastAPI application factory, dependency injection, rate limiting, versioned/clean REST endpoints. |
| `dashboard/` | Streamlit multi-view application consuming the FastAPI backend and displaying real analytics. |
| `reports/` | CSV and PDF export utilities for user analysis history and individual reports. |
| `cli/` | Typer command-line interface (`moodmentor analyze ...`) for text, TXT, and CSV processing. |

## 3. Data Privacy & Consent Design

- **Explicit Consent:** Users control `consent_store_text` and `consent_analytics` preferences.
- **Minimal Storage:** When `save_history=false` or storage consent is disabled (and `STORE_ORIGINAL_TEXT=false`), original raw text is omitted (`original_text=None`) or analysis is returned ephemerally without DB persistence.
- **No Sensitive Text in Logs:** Structured logging never prints raw journal content or credentials.
- **User Isolation:** Every `/history` and `/recommend` query filters strictly by authenticated `user_id`.
- **Cascading Deletion:** Deleting an analysis or account removes associated logs, recommendations, and feedback cleanly.

## 4. Database Entity Relationship Summary

- `users (1) ──< (N) journal_entries`
- `users (1) ──< (N) emotion_logs`
- `journal_entries (1) ──< (N) emotion_logs` (nullable FK for metadata-only logs)
- `emotion_logs (1) ──< (N) recommendations`
- `recommendations (1) ──< (N) recommendation_feedback`

