# MoodMentor Admin Setup & Bootstrap Guide

## 1. Apply Database Migrations

Before creating the first administrator account, ensure the database schema is migrated to `head` (currently `0003_user_token_version`):

```powershell
.\.venv\Scripts\Activate.ps1
alembic upgrade head
```

## 2. Create the Initial Administrator Account

MoodMentor does **not** expose any public Admin registration endpoint, and public `/auth/register` rejects `role="admin"`. Create the first administrator using the controlled CLI command:

### Interactive (recommended)
```powershell
moodmentor create-admin
```
You will be prompted for the administrator email and a hidden password (minimum 8 characters, confirmed twice).

### Non-interactive via Environment Variables
```powershell
$env:MOODMENTOR_ADMIN_EMAIL="admin@example.com"
$env:MOODMENTOR_ADMIN_PASSWORD="StrongAdminPassword123!"
moodmentor create-admin
```

- Passwords are hashed with `bcrypt` and never stored or logged in plain text.
- Duplicate administrator emails are rejected cleanly.
- Every bootstrap event is recorded in `admin_audit_logs` (`action="admin_created"`).

## 3. Start Backend and Dashboard

Terminal 1:
```powershell
uvicorn moodmentor.api.main:app --reload
```

Terminal 2:
```powershell
streamlit run src/moodmentor/dashboard/app.py
```

Open `http://127.0.0.1:8501`, select the **Admin Login** tab, and sign in with your administrator email and password. The frontend verifies your role via `GET /auth/me` and routes administrators to the **MoodMentor Admin Console** (non-admin accounts attempting **Admin Login** are denied access and have their session token revoked immediately).
