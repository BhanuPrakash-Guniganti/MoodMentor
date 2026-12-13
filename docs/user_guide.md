# MoodMentor User Guide

## Important Notice

MoodMentor is an emotional-tone analysis and well-being decision-support prototype. It is **not** a medical diagnostic system, mental-health assessment, or substitute for professional help.

## Using the Streamlit Dashboard

Start the FastAPI backend and Streamlit dashboard in two terminals:

```bash
uvicorn moodmentor.api.main:app --reload
streamlit run src/moodmentor/dashboard/app.py
```

### Workflow

1. **Register or Log In**: Use **User Login** to sign in, or switch to **Create Account** to register a standard user account and review your privacy consent toggles (`Save analysis history` and optional `Store original text`). (The **Admin Login** tab is restricted to administrator accounts created via `moodmentor create-admin`.)
2. **Offline M1 Preview**: Available on the login screen for quick local preprocessing and VADER polarity inspection without saving data.
3. **Text & File Analysis**:
   - Paste journal entries, emails, or reflections under **Direct Text**.
   - Upload UTF-8 `.txt` files (single document or line-by-line) under **TXT File Upload**.
   - Upload UTF-8 `.csv` files under **CSV File Upload** and choose the text column (default `text`).
   - Select `distilbert` (faster) or `bert` for emotion classification.
4. **Review Results**: Inspect VADER sentiment scores (`positive`, `negative`, `neutral`, `compound`), predicted emotions with confidence scores, and the non-clinical intensity estimate.
5. **Optional Well-Being Suggestions**: Review suggested actions and click **Accept / Helpful** or **Reject / Not Now** (with optional feedback notes).
6. **History & Emotional Trends**: Search, filter, and paginate past entries; inspect trend charts over configurable date windows; export reports as **CSV** or **PDF**; or confirm and delete individual entries.
7. **Privacy & Account Control**: Visit **Settings & Privacy** at any time to review account details, update your password, adjust consent preferences, or permanently delete your account. Use **Log Out** in the sidebar footer to end your session.

## Using the Command-Line Interface (CLI)

```bash
moodmentor --help
moodmentor analyze --text "I feel stressed about my work."
moodmentor analyze --file sample_data/sample_entries.txt
moodmentor analyze --csv sample_data/sample_entries.csv
moodmentor analyze --file sample_data/sample_entries.csv --output results.csv
moodmentor analyze --text "Quick baseline check" --no-emotions
```

