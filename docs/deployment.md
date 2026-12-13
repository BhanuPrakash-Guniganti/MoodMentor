# Deployment Guide

## Production Configuration Checklist

1. Set `APP_ENV=production` in environment variables.
2. Provide a cryptographically random `JWT_SECRET_KEY` (`openssl rand -hex 32`). Startup fails if a placeholder secret is used in production.
3. Configure PostgreSQL over TLS if remote (`DATABASE_URL=postgresql+psycopg://...`).
4. Set `STORE_ORIGINAL_TEXT=false` unless explicit raw-text retention is required and consented.
5. Set `ENABLE_DEMO_MODE=false` to disable the unauthenticated Offline M1 Baseline Preview tab in Streamlit.
6. Set `CORS_ORIGINS` to your exact dashboard origin(s) (for example `["https://moodmentor.example.com"]`); avoid `["*"]` when credentials are used.
7. Run behind a TLS-terminating reverse proxy (Nginx, Caddy, or cloud load balancer). For single-instance deployments, run `uvicorn` with 1 worker because JWT logout revocation and rate limiting use in-memory state.

## Docker Compose Deployment

> **Validation Note:** Docker Engine is not installed on the local Windows validation workstation, so `docker compose up --build` has not been executed at runtime here. In addition, `Dockerfile` does not copy `models/` into the image by default and no `.dockerignore` file is currently present; mount `./models:/app/models:ro` (or ensure the container has access to `models/distilbert-goemotions-v2/`) before running containerized inference, and verify container build + runtime against PostgreSQL on a Docker-enabled host.

```bash
cp .env.example .env
# Edit .env with secure production credentials and JWT_SECRET_KEY
docker compose up --build -d
```

This starts:
- `postgres` (`postgres:16-alpine`) with persistent `moodmentor_pgdata` volume and healthcheck.
- `api` running `alembic upgrade head` followed by `uvicorn moodmentor.api.main:app --host 0.0.0.0 --port 8000`.
- `dashboard` running `streamlit run src/moodmentor/dashboard/app.py --server.address 0.0.0.0 --server.port 8501`.

## Database Migrations & PostgreSQL Verification

> **PostgreSQL Verification Note:** ORM models and Alembic migrations (`0001_initial` -> `0002_admin_panel` -> `0003_user_token_version`) are designed for PostgreSQL compatibility (including `sa.true()`/`sa.false()` Boolean defaults), and PostgreSQL DDL compilation is verified in tests, while full end-to-end runtime execution so far has been validated on isolated SQLite databases rather than a live PostgreSQL server.

Apply schema updates cleanly before rolling out new API containers:
```bash
alembic upgrade head
python scripts/setup_database.py
```

To verify PostgreSQL integration tests against a live PostgreSQL instance:
```bash
docker compose up -d postgres
set DATABASE_URL=postgresql+psycopg://moodmentor:moodmentor_dev_password@localhost:5432/moodmentor
alembic upgrade head
uvicorn moodmentor.api.main:app --host 127.0.0.1 --port 8000
```

## Database Schema Summary

- `users`: Account credentials (`bcrypt` hash), `role`, `account_status`, `token_version` (incremented on password changes), consent flags, preferences.
- `journal_entries`: Entry metadata and optional `original_text` (null when storage is declined).
- `emotion_logs`: Sentiment scores, predicted emotions, confidence map, intensity estimate, model version.
- `recommendations`: Generated catalog suggestions linked to `users` and `emotion_logs`.
- `recommendation_feedback`: User `accepted`/`rejected` ratings, optional comments, and admin moderation status (`admin_status`, `admin_category`).
- `managed_recommendations`, `support_tickets`, `admin_audit_logs`, `security_events`: Admin catalog management, support feedback tickets, immutable audit trail, and security event logs.

All user-owned child tables reference `users.id` with `ON DELETE CASCADE` (or `ON DELETE SET NULL` on audit attribution) so account deletion cleans up user data safely.

