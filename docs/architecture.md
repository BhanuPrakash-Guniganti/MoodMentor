# MoodMentor Architecture (User + Admin Integrated System)

## 1. Overview

MoodMentor uses a unified layered architecture serving both the **User Module** and the **Admin Panel** from a single FastAPI backend, SQLAlchemy/Alembic database layer, and Streamlit frontend.

```text
+----------------------------------+     +----------------------------------+
|   Streamlit User Dashboard       |     |   Streamlit Admin Console        |
|   (role == "user")               |     |   (role == "admin")              |
+----------------+-----------------+     +----------------+-----------------+
                 |                                        |
                 +-------------------+--------------------+
                                     | HTTP/JSON + Bearer JWT
                                     v
+---------------------------------------------------------------------------+
|                     FastAPI Application (api/main.py)                     |
|  Public/User Routes: /health /auth/* /analyze /recommend /feedback /history
|  Admin Routes (Depends(get_current_admin)): /admin/*                      |
+--------------------+----------------------------------+-------------------+
                     |                                  |
                     v                                  v
+----------------------------------------+  +-------------------------------+
| Core Services (NLP, ML, Recommender)   |  | Admin Service (admin/)        |
| - ingestion/ preprocessing/ sentiment/ |  | - Aggregated analytics        |
| - emotion/ (BERT, DistilBERT)          |  | - User status & catalog CRUD  |
| - recommendations/ (catalog + DB sync) |  | - Feedback review & monitoring|
+--------------------+-------------------+  +---------------+---------------+
                     |                                      |
                     +------------------+-------------------+
                                        v
+---------------------------------------------------------------------------+
|              Persistence & Exports (database/, reports/)                  |
|  Tables: users, journal_entries, emotion_logs, recommendations,           |
|          recommendation_feedback, managed_recommendations,                |
|          support_tickets, admin_audit_logs, security_events               |
+---------------------------------------------------------------------------+
```

## 2. Role-Based Access Control (RBAC)

- Every user record stores `role` (`"user"` or `"admin"`).
- `POST /auth/register` uses `ConfigDict(extra="forbid")` and hardcodes `role="user"`.
- Administrator accounts can only be bootstrapped via `moodmentor create-admin`.
- Protected `/admin/*` endpoints verify both the signed JWT and the live database `User.role == "admin"` and `User.account_status == "active"` via `get_current_admin`.
- Unauthorized calls from ordinary users return `403 Forbidden` and emit a `SecurityEvent`.
- Last-active-admin protection blocks deactivation, suspension, or deletion of the final active administrator.
