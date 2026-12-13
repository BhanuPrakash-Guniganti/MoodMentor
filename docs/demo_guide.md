# MoodMentor End-to-End Demonstration Guide

This guide walks through all 18 demonstration scenarios using the included sample datasets (`sample_data/sample_entries.txt` and `sample_data/sample_entries.csv`). Scenarios 1–18 have been verified programmatically across the FastAPI backend, Typer CLI, and Streamlit `AppTest` suite; manual browser walkthrough follows the steps below.

## Prerequisites

Activate the virtual environment and ensure `.env` is configured:
```powershell
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
```

For PostgreSQL (via Docker):
```bash
docker compose up -d postgres
alembic upgrade head
```

Or for quick local SQLite demonstration when PostgreSQL is not installed locally:
```powershell
$env:DATABASE_URL="sqlite:///./moodmentor_demo.db"
alembic upgrade head
```

Start the FastAPI backend and Streamlit dashboard in two terminals:
```powershell
uvicorn moodmentor.api.main:app --reload
```
```powershell
streamlit run src/moodmentor/dashboard/app.py
```

---

## Demonstration Checklist (User & Admin Workflows)

### Part A — User Workspace (Scenarios 1–18)

1. **User Registration & Login:** Open `http://127.0.0.1:8501`, go to **Create Account**, register `demo@example.com`, and confirm redirect to the authenticated dashboard.
2. **Text Submission:** Open **Text Analysis -> Direct Text**, submit `"I feel stressed and overwhelmed with deadlines, though grateful for a supportive friend."`, and click **Analyze Text**.
3. **TXT File Upload:** Open **TXT File Upload**, upload `sample_data/sample_entries.txt`, and run batch analysis.
4. **CSV File Upload:** Open **CSV File Upload**, upload `sample_data/sample_entries.csv`, keep `text` selected, and run batch analysis.
5. **NLP Preprocessing:** Expand **NLP Preprocessing Details** to inspect cleaned text, NLTK tokens, negation-preserving filtered tokens, and spaCy lemmas.
6. **VADER Sentiment Result:** Observe positive/negative/neutral/compound scores and overall polarity label.
7. **DistilBERT (7-Class Ekman) / BERT Comparison:** Inspect 7 Ekman emotion categories (`anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`) from local `distilbert-goemotions-v2`, or compare against 6-class pretrained `bert`.
8. **Confidence Scores & Uncertainty Notice:** Review per-emotion confidence scores, intensity level, and the non-diagnostic uncertainty notice.
9. **Recommendation Generation:** Review the contextual well-being cards generated below the analysis.
10. **Recommendation Acceptance / Rejection & Support Tickets:** Click **Accept / Helpful** or **Reject / Not Now** on a card, then inspect **Feedback Analytics** and submit/review a support feedback ticket.
11. **Persistent History:** Open **Analysis History** to inspect saved analyses across sessions.
12. **Emotional Trend Dashboard:** Open **Main Dashboard** and **Emotional Trends** to view sentiment distribution, emotion counts, and the compound score timeline.
13. **PDF Export:** In **Analysis History**, click **Prepare PDF Export** and download `moodmentor_report.pdf`.
14. **CSV Export:** Click **Prepare CSV Export** and download `moodmentor_history.csv`.
15. **CLI Analysis:**
    ```bash
    moodmentor analyze --text "I feel stressed about my work."
    moodmentor analyze --file sample_data/sample_entries.txt
    moodmentor analyze --csv sample_data/sample_entries.csv
    moodmentor analyze --file sample_data/sample_entries.csv --output results.csv
    ```
16. **API Documentation:** Open `http://127.0.0.1:8000/docs` to inspect interactive OpenAPI schemas for `/auth/*`, `/analyze`, `/recommend`, `/feedback`, `/history`, `/account`, `/admin/*`, and `/health`.
17. **Invalid-Input Handling:** Try submitting whitespace-only text (`"   "`) or uploading a CSV missing the `text` column; confirm HTTP `422` and a clear UI error message.
18. **Privacy, Password Change & Deletion:** In **Settings & Privacy**, toggle `Allow storing my original text` off, verify password update (which invalidates prior JWTs), delete an individual entry in **Analysis History**, or test **Delete My Account Permanently** (`DELETE /account`), then click **Log Out**.

### Part B — Administrator Console Workflow

1. **CLI Provisioning:** After `alembic upgrade head`, run `moodmentor create-admin` (use a disposable admin account for demos).
2. **Admin Login:** Select the **Admin Login** tab in Streamlit (`http://127.0.0.1:8501`) and sign in.
3. **Platform Overview Dashboard:** Review aggregated user, analysis, recommendation, feedback KPIs, and sentiment/Ekman distributions.
4. **User Management:** Filter users, inspect anonymized account activity, toggle status (`active`/`suspended`), and observe last-admin protection.
5. **Recommendation Management:** Create, edit, toggle, or delete synthetic non-critical recommendations (safety-critical entries are protected).
6. **Feedback Management:** Filter rating feedback and user-submitted support tickets; update status (`reviewed`/`resolved`) and resolution notes.
7. **AI Model Monitoring:** Inspect DistilBERT v2 (`models/distilbert-goemotions-v2`), pretrained 6-class BERT, VADER, spaCy, and saved JSON evaluation metrics.
8. **Reports & Exports / Security & Profile:** Export aggregated Admin CSV/PDF reports, inspect **Security and System** events & immutable **Audit Logs**, review **Admin Profile**, and click **Log Out**.

