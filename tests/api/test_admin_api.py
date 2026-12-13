"""Comprehensive tests for MoodMentor Admin Panel RBAC, APIs, privacy, and audit logs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from moodmentor.authentication.auth_service import AuthService
from moodmentor.cli.main import app as cli_app
from moodmentor.emotion.base_classifier import EmotionPrediction, EmotionResult
from moodmentor.emotion.intensity import IntensityEstimate


def _mock_emotions(monkeypatch) -> None:
    def _fake_single(text: str, model_name: str = "distilbert", **_kwargs):
        label = "joy" if "happy" in text.lower() else "sadness"
        return EmotionResult(
            emotions=[EmotionPrediction(label=label, confidence=0.86, above_threshold=True)],
            all_scores={label: 0.86, "neutral": 0.08},
            primary_emotion=label,
            is_low_confidence=False,
            intensity=IntensityEstimate(level="moderate", score=0.70),
            model_name=model_name,  # type: ignore[arg-type]
            model_id="mock-model",
            model_version="test-1.0",
            is_multi_label=True,
            duration_ms=1.5,
        )

    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions", _fake_single)


def _create_admin_and_login(
    client: TestClient,
    db_session: Session,
    email: str = "admin@example.com",
    password: str = "AdminStrongPass123!",
) -> tuple[str, str]:
    admin = AuthService(db_session).create_admin_user(email=email, password=password)
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()["access_token"], admin.id


def _register_user_and_login(
    client: TestClient,
    email: str,
    password: str = "UserStrongPass123!",
    *,
    consent_store_text: bool = True,
) -> str:
    reg = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "consent_store_text": consent_store_text,
            "consent_analytics": True,
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()["access_token"]


def test_cli_create_admin_and_duplicate_protection(isolated_env) -> None:
    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        ["create-admin", "--email", "cli_admin@example.com", "--password", "CliAdminPass123!"],
    )
    assert res.exit_code == 0, res.output
    assert "Administrator account created" in res.output

    # Duplicate admin creation must fail cleanly
    dup = runner.invoke(
        cli_app,
        ["create-admin", "--email", "cli_admin@example.com", "--password", "CliAdminPass123!"],
    )
    assert dup.exit_code == 1


def test_admin_rbac_escalation_prevention_and_last_admin_guard(
    api_client: TestClient,
    db_session: Session,
) -> None:
    # Public registration must reject role field
    esc = api_client.post(
        "/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "StrongPassword123!",
            "role": "admin",
        },
    )
    assert esc.status_code == 422

    # Unauthenticated access to Admin API returns 401
    assert api_client.get("/admin/dashboard").status_code == 401
    assert api_client.get("/admin/users").status_code == 401

    # Ordinary user access to Admin API returns 403
    user_tok = _register_user_and_login(api_client, "ordinary@example.com")
    assert (
        api_client.get("/admin/dashboard", headers={"Authorization": f"Bearer {user_tok}"}).status_code
        == 403
    )
    assert (
        api_client.patch(
            "/admin/recommendations/breath-box-4444",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {user_tok}"},
        ).status_code
        == 403
    )

    # Admin login succeeds & invalid password fails
    admin_tok, admin_id = _create_admin_and_login(api_client, db_session)
    bad = api_client.post(
        "/auth/login",
        json={"email": "admin@example.com", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401

    # Last active admin cannot be deactivated, deleted by admin, or self-deleted
    h_adm = {"Authorization": f"Bearer {admin_tok}"}
    deact = api_client.patch(
        f"/admin/users/{admin_id}/status",
        json={"account_status": "inactive"},
        headers=h_adm,
    )
    assert deact.status_code == 409

    self_del = api_client.delete("/account", headers=h_adm)
    assert self_del.status_code == 409

    adm_del = api_client.delete(f"/admin/users/{admin_id}", headers=h_adm)
    assert adm_del.status_code == 409

    # Admin password change
    wrong_pw = api_client.post(
        "/admin/profile/change-password",
        json={"current_password": "WrongCurrentPassword", "new_password": "NewAdminPassword123!"},
        headers=h_adm,
    )
    assert wrong_pw.status_code == 401

    ok_pw = api_client.post(
        "/admin/profile/change-password",
        json={"current_password": "AdminStrongPass123!", "new_password": "NewAdminPassword123!"},
        headers=h_adm,
    )
    assert ok_pw.status_code == 200
    relogin = api_client.post(
        "/auth/login",
        json={"email": "admin@example.com", "password": "NewAdminPassword123!"},
    )
    assert relogin.status_code == 200


def test_admin_dashboard_user_management_emotion_analytics_and_privacy(
    api_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    _mock_emotions(monkeypatch)
    admin_tok, _ = _create_admin_and_login(api_client, db_session)
    h_adm = {"Authorization": f"Bearer {admin_tok}"}

    # Empty dashboard works cleanly
    empty_dash = api_client.get("/admin/dashboard", headers=h_adm)
    assert empty_dash.status_code == 200
    assert empty_dash.json()["total_analyses"] == 0
    assert set(empty_dash.json()["ekman_emotion_counts"].keys()) == {
        "anger",
        "disgust",
        "fear",
        "joy",
        "sadness",
        "surprise",
        "neutral",
    }

    # Register user and run analysis with sensitive journal text
    secret_journal = "SUPER_PRIVATE_JOURNAL_TEXT_999 I feel very happy today!"
    user_tok = _register_user_and_login(api_client, "privacy_user@example.com")
    h_usr = {"Authorization": f"Bearer {user_tok}"}
    an_res = api_client.post(
        "/analyze",
        json={"text": secret_journal, "model": "distilbert", "save_history": True, "source_type": "text"},
        headers=h_usr,
    )
    assert an_res.status_code == 200
    analysis_id = an_res.json()["analysis_id"]
    api_client.post("/recommend", json={"analysis_id": analysis_id}, headers=h_usr)

    # Dashboard & emotion analytics reflect real counts and exclude private journal text
    dash = api_client.get("/admin/dashboard", headers=h_adm)
    assert dash.status_code == 200
    d_body = dash.json()
    assert d_body["total_users"] == 2
    assert d_body["active_users"] == 2
    assert d_body["total_analyses"] == 1
    assert d_body["ekman_emotion_counts"]["joy"] == 1
    assert secret_journal not in dash.text

    emo_an = api_client.get("/admin/analytics/emotions?emotion=joy", headers=h_adm)
    assert emo_an.status_code == 200
    assert emo_an.json()["total_analyses"] == 1
    assert emo_an.json()["sentiment_percentages"]["positive"] == 100.0
    assert secret_journal not in emo_an.text

    # Future date filter returns 0 cleanly
    future_start = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    future_dash = api_client.get(
        "/admin/dashboard",
        params={"start_date": future_start},
        headers=h_adm,
    )
    assert future_dash.status_code == 200
    assert future_dash.json()["total_analyses"] == 0

    # User list, search, inspect, deactivate, reactivate
    users_res = api_client.get("/admin/users?search=privacy_user", headers=h_adm)
    assert users_res.status_code == 200
    assert users_res.json()["total"] == 1
    target_id = users_res.json()["items"][0]["id"]
    assert "password_hash" not in users_res.text
    assert secret_journal not in users_res.text

    detail = api_client.get(f"/admin/users/{target_id}", headers=h_adm)
    assert detail.status_code == 200
    assert detail.json()["analysis_count"] == 1
    assert secret_journal not in detail.text

    deact = api_client.patch(
        f"/admin/users/{target_id}/status",
        json={"account_status": "suspended"},
        headers=h_adm,
    )
    assert deact.status_code == 200

    # Suspended user cannot log in or call API
    blocked_login = api_client.post(
        "/auth/login",
        json={"email": "privacy_user@example.com", "password": "UserStrongPass123!"},
    )
    assert blocked_login.status_code == 401

    react = api_client.patch(
        f"/admin/users/{target_id}/status",
        json={"account_status": "active"},
        headers=h_adm,
    )
    assert react.status_code == 200


def test_admin_recommendations_feedback_models_reports_and_audit(
    api_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    _mock_emotions(monkeypatch)
    admin_tok, _ = _create_admin_and_login(api_client, db_session)
    h_adm = {"Authorization": f"Bearer {admin_tok}"}
    user_tok = _register_user_and_login(api_client, "fb_user@example.com")
    h_usr = {"Authorization": f"Bearer {user_tok}"}

    # Recommendation CRUD + safety-critical protection
    recs_list = api_client.get("/admin/recommendations", headers=h_adm)
    assert recs_list.status_code == 200
    assert len(recs_list.json()["items"]) >= 10

    # Safety-critical item cannot be deactivated or deleted
    assert (
        api_client.patch(
            "/admin/recommendations/support-human-care",
            json={"is_active": False},
            headers=h_adm,
        ).status_code
        == 409
    )
    assert (
        api_client.delete("/admin/recommendations/support-human-care", headers=h_adm).status_code
        == 409
    )

    # Create, edit, deactivate custom recommendation
    bad_rec = api_client.post(
        "/admin/recommendations",
        json={
            "catalog_id": "x",
            "title": "Bad",
            "description": "short",
            "category": "invalid_cat",
            "optional_action": "do it",
            "target_emotions": [],
            "target_sentiments": [],
        },
        headers=h_adm,
    )
    assert bad_rec.status_code == 422

    created = api_client.post(
        "/admin/recommendations",
        json={
            "catalog_id": "custom-gratitude-jar",
            "title": "Add One Gratitude Note",
            "description": "Writing down one concrete positive detail reinforces helpful perspective.",
            "category": "positive_activity",
            "optional_action": "Write one sentence about a helpful moment today.",
            "target_emotions": ["joy"],
            "target_sentiments": ["positive"],
            "min_intensity": "low",
        },
        headers=h_adm,
    )
    assert created.status_code == 201

    edited = api_client.patch(
        "/admin/recommendations/custom-gratitude-jar",
        json={"title": "Add One Gratitude Reflection", "is_active": False},
        headers=h_adm,
    )
    assert edited.status_code == 200
    assert edited.json()["is_active"] is False

    # User submits recommendation feedback + support ticket
    an = api_client.post(
        "/analyze",
        json={"text": "I feel happy today!", "model": "distilbert", "save_history": True},
        headers=h_usr,
    ).json()
    rec_out = api_client.post(
        "/recommend",
        json={"analysis_id": an["analysis_id"]},
        headers=h_usr,
    ).json()["recommendations"]
    fb_res = api_client.post(
        f"/recommend/{rec_out[0]['recommendation_id']}/feedback",
        json={"status": "accepted", "comment": "Useful prompt"},
        headers=h_usr,
    )
    assert fb_res.status_code == 200
    fb_id = fb_res.json()["feedback_id"]

    ticket_res = api_client.post(
        "/feedback",
        json={
            "category": "application_bug",
            "subject": "CSV column selector tip",
            "description": "Would like clearer hint on UTF-8 CSV uploads.",
        },
        headers=h_usr,
    )
    assert ticket_res.status_code == 201
    ticket_id = ticket_res.json()["id"]

    # Admin lists and resolves both feedback items
    adm_fb = api_client.get("/admin/feedback", headers=h_adm)
    assert adm_fb.status_code == 200
    assert adm_fb.json()["total"] == 2

    upd_fb = api_client.patch(
        f"/admin/feedback/{fb_id}",
        json={"status": "reviewed" if False else "under_review", "admin_note": "Reviewed by admin"},
        headers=h_adm,
    )
    assert upd_fb.status_code == 200

    upd_t = api_client.patch(
        f"/admin/feedback/{ticket_id}",
        json={"status": "resolved", "admin_note": "Added hint in user guide"},
        headers=h_adm,
    )
    assert upd_t.status_code == 200

    # AI Model Monitoring loads preserved evaluation reports without modifying weights
    models_res = api_client.get("/admin/models", headers=h_adm)
    assert models_res.status_code == 200
    eval_records = models_res.json()["evaluations"]["records"]
    assert any(r.get("macro_f1") == 0.483 for r in eval_records)
    assert any(r.get("macro_f1") == 0.4892 for r in eval_records)

    # Admin CSV & PDF reports exclude private journal text
    csv_res = api_client.get("/admin/reports/export/csv", headers=h_adm)
    assert csv_res.status_code == 200
    assert b"total_analyses" in csv_res.content
    assert b"I feel happy today!" not in csv_res.content

    pdf_res = api_client.get("/admin/reports/export/pdf", headers=h_adm)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # System health & immutable audit logs
    sys_h = api_client.get("/admin/system/health", headers=h_adm)
    assert sys_h.status_code == 200
    assert sys_h.json()["status"] == "ok"
    assert "jwt_secret_key" not in sys_h.text.lower()

    logs_res = api_client.get("/admin/system/audit-logs", headers=h_adm)
    assert logs_res.status_code == 200
    actions = {row["action"] for row in logs_res.json()["items"]}
    assert {
        "admin_created",
        "admin_login",
        "recommendation_created",
        "recommendation_updated",
        "feedback_status_updated",
        "admin_report_exported",
    }.issubset(actions)


def test_cli_create_admin_requires_alembic_schema_and_pg_boolean_defaults_valid(
    tmp_path,
    monkeypatch,
) -> None:
    from scripts.setup_database import mask_database_url
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    from moodmentor.config import reset_settings_cache
    from moodmentor.database.connection import get_engine, reset_engine_cache
    from moodmentor.database.models import ManagedRecommendation

    # 1. PostgreSQL DDL must use boolean defaults, never integer/string '1'/'0'
    ddl = str(CreateTable(ManagedRecommendation.__table__).compile(dialect=postgresql.dialect()))
    assert "DEFAULT '1'" not in ddl and "DEFAULT '0'" not in ddl
    assert "default true" in ddl.lower() and "default false" in ddl.lower()

    # 2. setup_database URL masking must never expose passwords
    masked = mask_database_url("postgresql+psycopg://admin:SuperSecret99!@db.internal:5432/mood")
    assert "SuperSecret99!" not in masked
    assert "***" in masked

    # 3. create-admin must not bypass Alembic by running create_all() on an empty DB
    empty_db = tmp_path / "unmigrated.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{empty_db.as_posix()}")
    reset_settings_cache()
    reset_engine_cache()
    try:
        runner = CliRunner()
        res = runner.invoke(
            cli_app,
            ["create-admin", "--email", "unmigrated@example.com", "--password", "StrongPass123!"],
        )
        assert res.exit_code == 1
        assert "alembic upgrade head" in res.output
        assert sa_inspect(get_engine()).get_table_names() == []
    finally:
        get_engine().dispose()
        reset_engine_cache()
        reset_settings_cache()


def test_alembic_migrations_reach_token_version_head_and_support_cli_admin(
    tmp_path,
    monkeypatch,
) -> None:
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import inspect as sa_inspect

    from moodmentor.config import reset_settings_cache
    from moodmentor.database.connection import get_engine, reset_engine_cache

    db_file = tmp_path / "alembic_phase8.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    reset_settings_cache()
    reset_engine_cache()

    try:
        repo_root = Path(__file__).resolve().parents[2]
        cfg = Config(str(repo_root / "alembic.ini"))
        cfg.set_main_option(
            "script_location",
            str(repo_root / "src" / "moodmentor" / "database" / "migrations"),
        )
        command.upgrade(cfg, "head")

        script = ScriptDirectory.from_config(cfg)
        assert script.get_current_head() == "0003_user_token_version"

        insp = sa_inspect(get_engine())
        user_cols = {c["name"] for c in insp.get_columns("users")}
        assert "token_version" in user_cols
        assert "role" in user_cols

        runner = CliRunner()
        res = runner.invoke(
            cli_app,
            ["create-admin", "--email", "migrated_admin@example.com", "--password", "StrongPass123!"],
        )
        assert res.exit_code == 0, res.output
    finally:
        get_engine().dispose()
        reset_engine_cache()
        reset_settings_cache()
