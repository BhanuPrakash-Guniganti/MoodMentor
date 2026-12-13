# MoodMentor Admin Panel Guide

## 1. User vs Admin Login & Permissions

The login screen provides two separate sign-in portals:

- **User Login** (`User Log In`): Standard user sign-in (`POST /auth/login` + `GET /auth/me` role routing).
- **Admin Login** (`Admin Log In`): Administrator sign-in portal. Selecting **Admin Login** never grants administrator privileges—ordinary users (`role="user"`) attempting to sign in through **Admin Login** receive an access-denied message and their session token is revoked via `POST /auth/logout`. Public registration (`Create Account`) creates `role="user"` accounts only; administrators are bootstrapped solely via `moodmentor create-admin`.

| Capability | Ordinary User (`role="user"`) | Administrator (`role="admin"`) |
|---|---|---|
| Submit personal text / TXT / CSV for analysis | Yes | Optional via API (User Dashboard hidden in Admin Console) |
| View & export own private history | Yes | Own records only |
| Read other users' private journal text | **No** | **No** (Privacy enforced; Admin views anonymized aggregates only) |
| Manage user account statuses (`active`, `inactive`, `suspended`) | **No** | **Yes** (`PATCH /admin/users/{id}/status`) |
| View platform-wide aggregate emotion analytics | **No** | **Yes** (`/admin/analytics/*`) |
| Create / edit / deactivate recommendations | **No** | **Yes** (`/admin/recommendations*`) |
| Review & resolve feedback / complaints | **No** | **Yes** (`/admin/feedback*`) |
| Monitor AI models & evaluation reports (read-only) | **No** | **Yes** (`/admin/models*`) |
| Export anonymized platform CSV / PDF reports | **No** | **Yes** (`/admin/reports/export/*`) |
| View immutable audit logs & security events | **No** | **Yes** (`/admin/system/*`) |

## 2. Admin Console Navigation

1. **Dashboard:** Summary KPIs (total/active/inactive users, analyses, recommendations, feedback), date presets (`Today`, `Last 7 Days`, `Last 30 Days`, `Last 90 Days`, `Custom Range`, `All Time`), sentiment & 7-class Ekman emotion distributions, registration trends, daily/weekly/monthly activity, recommendation categories, feedback status, and TXT/CSV/text source counts.
2. **User Management:** Search by email/ID, filter by status/role/date, paginate, inspect aggregate activity counts, activate/deactivate/suspend accounts with confirmation, and delete non-last-admin accounts with confirmation.
3. **Emotion Analytics:** Filter anonymized aggregates by date range, sentiment, Ekman emotion, and model (`distilbert` / `bert`). Private journal text is never displayed.
4. **Recommendation Management:** Browse, search, filter, create, edit, activate/deactivate, and delete non-safety-critical recommendations. Safety-critical `human_support` recommendations are protected from deletion and deactivation.
5. **Feedback Management:** Filter and review both `RecommendationFeedback` ratings and user `SupportTicket` complaints; update status (`pending`, `under_review`, `resolved`, `rejected`), category, and resolution notes (all audited).
6. **AI Model Monitoring:** Read-only availability and evaluation comparisons across DistilBERT, BERT, VADER, and spaCy (`models/evaluation_report.json` baseline and `models/evaluation_report_v2.json` GoEmotions v2 validation `0.4892` / 7-class test `0.4830` / micro F1 `0.5763`), clearly distinguishing validation vs test splits and displaying `"Not available"` for unmeasured fields.
7. **Reports and Analytics:** Export anonymized platform summary reports in CSV (formula-sanitized) and PDF (XML-escaped).
8. **Security and System:** Monitor API health, DB connectivity, failed login counts, file processing error counts, immutable `admin_audit_logs`, and `security_events`.
9. **Admin Profile:** View account metadata and securely change password (verifying current password via `bcrypt`).

- **Log Out (Sidebar Action):** Single dedicated button at the bottom of the navigation sidebar that revokes the current JWT token (`jti`), records `admin_logout` in audit logs, and returns to the login portal.
