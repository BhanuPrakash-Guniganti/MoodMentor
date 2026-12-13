# MoodMentor REST API Reference

When the FastAPI server is running (`uvicorn moodmentor.api.main:app --reload`), interactive OpenAPI docs are available at:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Authentication

All analysis, recommendation, history, and account endpoints require a Bearer JWT token:
`Authorization: Bearer <access_token>`

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | No | Service status, version, default model, and database connectivity check. |
| `POST` | `/auth/register` | No | Register user with bcrypt-hashed password and privacy consent preferences. |
| `POST` | `/auth/login` | No | Authenticate and receive a signed JWT access token. |
| `POST` | `/auth/logout` | Yes | Revoke the current JWT token ID (`jti`). |
| `GET` | `/auth/me` | Yes | Return the authenticated user's profile and preferences. |
| `PATCH` | `/auth/preferences` | Yes | Update `consent_store_text`, `consent_analytics`, and `preferred_categories`. |
| `DELETE` | `/account` | Yes | Permanently delete account and cascade-delete all user data. |
| `POST` | `/analyze` | Yes | Validate, preprocess, run VADER + BERT/DistilBERT, optionally persist log. |
| `POST` | `/analyze/upload` | Yes | Multipart `.txt` or `.csv` batch analysis with skipped-row validation report. |
| `POST` | `/recommend` | Yes | Generate ranked optional suggestions from `analysis_id` or emotion scores. |
| `GET` | `/recommend` | Yes | List user's previously generated recommendations. |
| `GET` | `/recommend/summary` | Yes | Return accepted/rejected feedback counts and acceptance rate. |
| `POST` | `/recommend/{recommendation_id}/feedback` | Yes | Record `accepted` or `rejected` feedback with optional comment. |
| `GET` | `/history` | Yes | Paginated, filterable (`start_date`, `end_date`, `sentiment`, `emotion`, `search`) history. |
| `GET` | `/history/trends` | Yes | Aggregated sentiment counts, emotion counts, timeline, and feedback summary. |
| `GET` | `/history/export/csv` | Yes | Download user's analysis history as UTF-8 CSV. |
| `GET` | `/history/export/pdf` | Yes | Download user's analysis history as a formatted PDF report. |
| `DELETE` | `/history/{analysis_id}` | Yes | Delete a specific analysis record and linked text/recommendations. |
| `POST` | `/feedback` | Yes | Submit general platform, emotion accuracy, or bug support feedback. |
| `GET` | `/feedback` | Yes | List the authenticated user's submitted support feedback tickets. |

## Admin Endpoints (`Authorization: Bearer <admin_token>`, `role == "admin"`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/admin/dashboard` | Database-derived platform summary, distributions, trends, and source counts (`start_date`, `end_date`). |
| `GET` | `/admin/users` | Paginated user listing with search (`email`/`id`), `status`, `role`, and date filters (no secrets/journal text). |
| `GET` | `/admin/users/{user_id}` | User metadata and aggregate activity counts (no private journal text). |
| `PATCH` | `/admin/users/{user_id}/status` | Update account status (`active`, `inactive`, `suspended`) with last-admin guard and audit log. |
| `DELETE` | `/admin/users/{user_id}` | Delete user account with last-admin guard, cascade deletion, and audit log. |
| `GET` | `/admin/analytics/emotions` | Anonymized aggregate emotion/sentiment/model stats (`start_date`, `end_date`, `sentiment`, `emotion`, `model`). |
| `GET` | `/admin/analytics/sentiment` | Aggregate sentiment counts and percentages. |
| `GET` | `/admin/analytics/activity` | Daily and monthly analysis counts and model usage breakdown. |
| `GET` | `/admin/recommendations` | List DB-managed recommendation catalog items. |
| `POST` | `/admin/recommendations` | Create a new recommendation catalog item (validated + audited). |
| `PATCH` | `/admin/recommendations/{catalog_id}` | Edit or activate/deactivate a recommendation (safety-critical items protected). |
| `DELETE` | `/admin/recommendations/{catalog_id}` | Delete a non-safety-critical recommendation (audited). |
| `GET` | `/admin/feedback` | List recommendation ratings and user support tickets with search/category/status filters. |
| `PATCH` | `/admin/feedback/{feedback_id}` | Update review `status` (`pending`, `under_review`, `resolved`, `rejected`), `category`, and `admin_note` (audited). |
| `GET` | `/admin/models` | Read-only model availability and evaluation summaries. |
| `GET` | `/admin/models/evaluations` | Detailed validation and test evaluation reports from `models/*.json`. |
| `GET` | `/admin/reports/export/csv` | Export anonymized platform summary as formula-sanitized CSV (audited). |
| `GET` | `/admin/reports/export/pdf` | Export anonymized platform summary as XML-escaped PDF (audited). |
| `GET` | `/admin/system/health` | API health, DB backend/status, model availability, failed-login & upload-error counts. |
| `GET` | `/admin/system/audit-logs` | Read-only paginated immutable administrative audit logs. |
| `GET` | `/admin/system/security-events` | Read-only paginated security and operational events. |
| `POST` | `/admin/profile/change-password` | Securely update the authenticated admin's password (verifies current password). |

## Example `/analyze` Request & Response

Request:
```json
{
  "text": "I have been feeling overwhelmed by my workload.",
  "model": "distilbert",
  "save_history": true
}
```

Response codes:
- `200 OK`: Structured `AnalyzeResponse` with sentiment, emotions, intensity, and metadata.
- `401 Unauthorized`: Missing, invalid, expired, or revoked JWT token.
- `422 Unprocessable Entity`: Empty text or validation failure.
- `429 Too Many Requests`: Per-client rate limit exceeded.
- `503 Service Unavailable`: Database or model checkpoint unavailable.

