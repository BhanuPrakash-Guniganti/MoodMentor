"""API tests for authentication, JWT validation, authorization isolation, and security."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from moodmentor.authentication.jwt_handler import create_access_token


def _register_and_login(
    client: TestClient,
    email: str,
    password: str = "StrongPassword123!",
    *,
    consent_store_text: bool = False,
) -> tuple[str, dict]:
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
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return token, reg.json()


def test_register_duplicate_and_login_failures(api_client: TestClient) -> None:
    token, user = _register_and_login(api_client, "alice@example.com")
    assert user["email"] == "alice@example.com"
    assert "password" not in user
    assert "password_hash" not in user

    # Duplicate email conflict
    dup = api_client.post(
        "/auth/register",
        json={"email": "alice@example.com", "password": "AnotherPassword123!"},
    )
    assert dup.status_code == 409

    # Wrong password
    bad_login = api_client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # /auth/me works with valid token
    me = api_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_expired_and_logged_out_tokens_rejected(api_client: TestClient) -> None:
    token, user = _register_and_login(api_client, "bob@example.com")

    # Expired token rejected
    expired_token, _ = create_access_token(
        subject=user["id"],
        email=user["email"],
        expires_delta=timedelta(seconds=-10),
    )
    res_exp = api_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert res_exp.status_code == 401

    # Logout revokes valid token
    logout_res = api_client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert logout_res.status_code == 200

    res_revoked = api_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res_revoked.status_code == 401


def test_cross_user_history_and_feedback_isolation(
    api_client: TestClient,
    monkeypatch,
) -> None:
    # Stub emotion prediction to keep auth isolation test fast and deterministic
    from moodmentor.emotion.base_classifier import EmotionPrediction, EmotionResult
    from moodmentor.emotion.intensity import IntensityEstimate

    def _fake_predict(*_args, **_kwargs):
        return EmotionResult(
            emotions=[EmotionPrediction(label="sadness", confidence=0.82, above_threshold=True)],
            all_scores={"sadness": 0.82, "neutral": 0.10},
            primary_emotion="sadness",
            is_low_confidence=False,
            intensity=IntensityEstimate(level="moderate", score=0.68),
            model_name="distilbert",
            model_id="test-stub",
            model_version="1.0",
            is_multi_label=True,
            duration_ms=1.0,
        )

    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions", _fake_predict)

    token_a, _ = _register_and_login(api_client, "usera@example.com")
    token_b, _ = _register_and_login(api_client, "userb@example.com")

    analyze_resp = api_client.post(
        "/analyze",
        json={"text": "Feeling quite sad and drained today.", "model": "distilbert"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert analyze_resp.status_code == 200
    analysis_id = analyze_resp.json()["analysis_id"]

    rec_resp = api_client.post(
        "/recommend",
        json={"analysis_id": analysis_id},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rec_resp.status_code == 200
    rec_id = rec_resp.json()["recommendations"][0]["recommendation_id"]

    # User B cannot see User A's history, delete it, recommend from it, or rate it
    hist_b = api_client.get("/history", headers={"Authorization": f"Bearer {token_b}"})
    assert hist_b.status_code == 200
    assert hist_b.json()["total"] == 0

    del_b = api_client.delete(
        f"/history/{analysis_id}", headers={"Authorization": f"Bearer {token_b}"}
    )
    assert del_b.status_code == 404

    rec_b = api_client.post(
        "/recommend",
        json={"analysis_id": analysis_id},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert rec_b.status_code == 404

    fb_b = api_client.post(
        f"/recommend/{rec_id}/feedback",
        json={"status": "accepted"},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert fb_b.status_code == 404


def test_account_deletion_cascades_and_invalidates_login(api_client: TestClient) -> None:
    token, _ = _register_and_login(api_client, "delete_me@example.com")
    del_resp = api_client.delete("/account", headers={"Authorization": f"Bearer {token}"})
    assert del_resp.status_code == 200

    # Token is revoked and login fails
    me_resp = api_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 401

    login_resp = api_client.post(
        "/auth/login",
        json={"email": "delete_me@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 401


def test_store_original_text_env_does_not_override_user_opt_out(
    api_client: TestClient,
    monkeypatch,
) -> None:
    from moodmentor.config import reset_settings_cache
    from moodmentor.emotion.base_classifier import EmotionPrediction, EmotionResult
    from moodmentor.emotion.intensity import IntensityEstimate

    monkeypatch.setenv("STORE_ORIGINAL_TEXT", "true")
    reset_settings_cache()

    def _fake_predict(*_args, **_kwargs):
        return EmotionResult(
            emotions=[EmotionPrediction(label="joy", confidence=0.80, above_threshold=True)],
            all_scores={"joy": 0.80, "neutral": 0.10},
            primary_emotion="joy",
            is_low_confidence=False,
            intensity=IntensityEstimate(level="moderate", score=0.65),
            model_name="distilbert",
            model_id="test-stub",
            model_version="1.0",
            is_multi_label=True,
            duration_ms=1.0,
        )

    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions", _fake_predict)

    token, _ = _register_and_login(api_client, "optout@example.com", consent_store_text=False)
    resp = api_client.post(
        "/analyze",
        json={"text": "Private reflection that must not be saved.", "model": "distilbert", "save_history": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["text_stored"] is False
    hist = api_client.get("/history", headers={"Authorization": f"Bearer {token}"})
    assert hist.json()["items"][0]["text_preview"] is None


def test_user_password_change_requires_valid_current_password(api_client: TestClient) -> None:
    token, _ = _register_and_login(api_client, "pw_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    bad_resp = api_client.post(
        "/auth/change-password",
        json={"current_password": "WrongPassword123!", "new_password": "NewStrongPassword456!"},
        headers=headers,
    )
    assert bad_resp.status_code == 401

    ok_resp = api_client.post(
        "/auth/change-password",
        json={"current_password": "StrongPassword123!", "new_password": "NewStrongPassword456!"},
        headers=headers,
    )
    assert ok_resp.status_code == 200

    old_login = api_client.post(
        "/auth/login",
        json={"email": "pw_user@example.com", "password": "StrongPassword123!"},
    )
    assert old_login.status_code == 401

    new_login = api_client.post(
        "/auth/login",
        json={"email": "pw_user@example.com", "password": "NewStrongPassword456!"},
    )
    assert new_login.status_code == 200


def test_password_change_invalidates_prior_jwt_and_preserves_auth_flows(
    api_client: TestClient,
    db_session,
) -> None:
    from moodmentor.authentication.auth_service import AuthService

    # 1. User login with original password -> old JWT works
    old_user_token, _ = _register_and_login(api_client, "rotate_user@example.com")
    assert (
        api_client.get("/auth/me", headers={"Authorization": f"Bearer {old_user_token}"}).status_code
        == 200
    )

    # 2. Password change increments token_version
    chg = api_client.post(
        "/auth/change-password",
        json={"current_password": "StrongPassword123!", "new_password": "RotatedPassword789!"},
        headers={"Authorization": f"Bearer {old_user_token}"},
    )
    assert chg.status_code == 200

    # 3. Old JWT rejected immediately; old password login rejected
    assert (
        api_client.get("/auth/me", headers={"Authorization": f"Bearer {old_user_token}"}).status_code
        == 401
    )
    assert (
        api_client.post(
            "/auth/login",
            json={"email": "rotate_user@example.com", "password": "StrongPassword123!"},
        ).status_code
        == 401
    )

    # 4 & 5. New password login succeeds and new JWT accepted
    new_login = api_client.post(
        "/auth/login",
        json={"email": "rotate_user@example.com", "password": "RotatedPassword789!"},
    )
    assert new_login.status_code == 200
    new_user_token = new_login.json()["access_token"]
    me_res = api_client.get("/auth/me", headers={"Authorization": f"Bearer {new_user_token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "rotate_user@example.com"

    # 6. Explicit logout revokes new JWT cleanly
    assert (
        api_client.post("/auth/logout", headers={"Authorization": f"Bearer {new_user_token}"}).status_code
        == 200
    )
    assert (
        api_client.get("/auth/me", headers={"Authorization": f"Bearer {new_user_token}"}).status_code
        == 401
    )

    # 7 & 8. Admin password change also invalidates prior admin JWT while preserving admin & user auth
    AuthService(db_session).create_admin_user(
        email="rotate_admin@example.com", password="AdminPassword123!"
    )
    adm_login1 = api_client.post(
        "/auth/login",
        json={"email": "rotate_admin@example.com", "password": "AdminPassword123!"},
    )
    assert adm_login1.status_code == 200
    old_adm_token = adm_login1.json()["access_token"]
    assert (
        api_client.get("/admin/dashboard", headers={"Authorization": f"Bearer {old_adm_token}"}).status_code
        == 200
    )

    adm_chg = api_client.post(
        "/admin/profile/change-password",
        json={"current_password": "AdminPassword123!", "new_password": "AdminRotated456!"},
        headers={"Authorization": f"Bearer {old_adm_token}"},
    )
    assert adm_chg.status_code == 200

    # Prior admin JWT rejected after password change
    assert (
        api_client.get("/admin/dashboard", headers={"Authorization": f"Bearer {old_adm_token}"}).status_code
        == 401
    )
    # Re-login with new admin password succeeds
    adm_login2 = api_client.post(
        "/auth/login",
        json={"email": "rotate_admin@example.com", "password": "AdminRotated456!"},
    )
    assert adm_login2.status_code == 200
    new_adm_token = adm_login2.json()["access_token"]
    assert (
        api_client.get("/admin/dashboard", headers={"Authorization": f"Bearer {new_adm_token}"}).status_code
        == 200
    )


