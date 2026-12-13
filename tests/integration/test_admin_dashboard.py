"""Streamlit AppTest integration tests for the Admin Panel UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from moodmentor.api.main import create_app
from moodmentor.authentication.auth_service import AuthService
from moodmentor.dashboard.admin_pages import ADMIN_PAGES
from moodmentor.dashboard.api_client import ApiClientError, MoodMentorApiClient


def _app_path() -> str:
    return str(Path(__file__).resolve().parents[2] / "src" / "moodmentor" / "dashboard" / "app.py")


def test_admin_streamlit_console_renders_all_pages_and_user_isolation(
    isolated_env,
    db_session: Session,
    monkeypatch,
) -> None:
    AuthService(db_session).create_admin_user(
        email="ui_admin@example.com",
        password="AdminUiPassword123!",
    )

    fastapi_app = create_app()
    test_client = TestClient(fastapi_app)

    def _mock_request(self: MoodMentorApiClient, method: str, path: str, **kwargs):
        headers = {**self._headers(), **kwargs.pop("headers", {})}
        resp = test_client.request(method, path, headers=headers, **kwargs)
        if resp.status_code >= 400:
            raise ApiClientError(f"HTTP {resp.status_code}", status_code=resp.status_code)
        if "application/json" in resp.headers.get("content-type", ""):
            return resp.json()
        return resp.content

    monkeypatch.setattr(MoodMentorApiClient, "_request", _mock_request)

    # 1. Ordinary user registration must NOT show Admin Navigation
    at_user = AppTest.from_file(_app_path(), default_timeout=30)
    at_user.run()
    reg_email = next(w for w in at_user.text_input if w.label == "Email address")
    reg_pass = next(w for w in at_user.text_input if w.label == "Password (min 8 chars)")
    reg_email.input("regular_ui@example.com")
    reg_pass.input("UserUiPassword123!")
    next(b for b in at_user.button if "Create Account" in b.label).click().run()
    assert not at_user.exception
    assert "User Management" not in list(at_user.sidebar.radio[0].options)

    # 2. Admin login renders Admin Console with all 10 navigation items
    at_adm = AppTest.from_file(_app_path(), default_timeout=40)
    at_adm.run()
    assert len(at_adm.sidebar.radio) == 0
    assert any(b.label == "User Log In" for b in at_adm.button)
    assert any(b.label == "Admin Log In" for b in at_adm.button)

    login_email = next(w for w in at_adm.text_input if w.label == "Admin Email")
    login_pass = next(w for w in at_adm.text_input if w.label == "Admin Password")
    login_email.input("ui_admin@example.com")
    login_pass.input("AdminUiPassword123!")
    next(b for b in at_adm.button if b.label == "Admin Log In").click().run()
    assert not at_adm.exception

    nav = at_adm.sidebar.radio[0]
    assert list(nav.options) == ADMIN_PAGES
    assert "Logout" not in list(nav.options)
    assert any("MoodMentor" in m.value and "Admin Console" in m.value for m in at_adm.markdown)
    assert any("Total Users" in m.value for m in at_adm.markdown)

    for page_name in ADMIN_PAGES:
        at_adm.sidebar.radio[0].set_value(page_name).run()
        assert not at_adm.exception, f"Exception on Admin page {page_name}: {at_adm.exception}"
        if page_name == "AI Model Monitoring":
            kpi_markup = "\n".join(m.value for m in at_adm.markdown)
            for expected_model in ("DISTILBERT", "BERT", "NLTK VADER", "SPACY LEMMATIZER"):
                assert expected_model in kpi_markup
            assert '<div class="mm-kpi-label">MODEL</div>' not in kpi_markup

    # Verify User Management inspect aggregate activity control works
    at_adm.sidebar.radio[0].set_value("User Management").run()
    inspect_btn = next(b for b in at_adm.button if b.label == "Inspect Aggregate Activity")
    inspect_btn.click().run()
    assert not at_adm.exception

    # Verify Reports CSV & PDF prepare buttons populate download payloads
    at_adm.sidebar.radio[0].set_value("Reports and Analytics").run()
    next(b for b in at_adm.button if b.label == "Prepare Admin CSV Report").click().run()
    assert not at_adm.exception
    assert at_adm.session_state["adm_csv_bytes"]
    next(b for b in at_adm.button if b.label == "Prepare Admin PDF Report").click().run()
    assert not at_adm.exception
    assert at_adm.session_state["adm_pdf_bytes"]

    # Verify exactly one visible Logout control in Admin Console (sidebar bottom only)
    at_adm.sidebar.radio[0].set_value("Admin Profile").run()
    assert not at_adm.exception
    logout_ctrls = [
        b
        for b in at_adm.button
        if "Log Out" in b.label or "Logout" in b.label
    ]
    assert len(logout_ctrls) == 1
    assert logout_ctrls[0].key == "admin_sidebar_logout_btn"

    # Verify Logout via sidebar button clears session back to auth screen
    next(b for b in at_adm.sidebar.button if b.key == "admin_sidebar_logout_btn").click().run()
    assert not at_adm.exception
    assert at_adm.session_state["auth_token"] is None
    assert any(b.label == "User Log In" for b in at_adm.button)
    assert any(b.label == "Admin Log In" for b in at_adm.button)


def test_user_and_admin_login_portals_enforce_role_routing(
    isolated_env,
    db_session: Session,
    monkeypatch,
) -> None:
    """User Login opens User Dashboard; Admin Login denies ordinary users."""
    fastapi_app = create_app()
    test_client = TestClient(fastapi_app)

    def _mock_request(self: MoodMentorApiClient, method: str, path: str, **kwargs):
        headers = {**self._headers(), **kwargs.pop("headers", {})}
        resp = test_client.request(method, path, headers=headers, **kwargs)
        if resp.status_code >= 400:
            raise ApiClientError(f"HTTP {resp.status_code}", status_code=resp.status_code)
        if "application/json" in resp.headers.get("content-type", ""):
            return resp.json()
        return resp.content

    monkeypatch.setattr(MoodMentorApiClient, "_request", _mock_request)

    # Register a standard user through the Create Account tab
    at_reg = AppTest.from_file(_app_path(), default_timeout=40)
    at_reg.run()
    assert len(at_reg.sidebar.radio) == 0

    next(w for w in at_reg.text_input if w.label == "Email address").input(
        "portal_user@example.com"
    )
    next(w for w in at_reg.text_input if w.label == "Password (min 8 chars)").input(
        "PortalUserPass123!"
    )
    next(b for b in at_reg.button if b.label == "Create Account").click().run()
    assert not at_reg.exception
    assert len(at_reg.sidebar.radio) > 0
    assert "Main Dashboard" in list(at_reg.sidebar.radio[0].options)

    # Ordinary user entering valid credentials into Admin Login is denied
    at_denied = AppTest.from_file(_app_path(), default_timeout=40)
    at_denied.run()
    next(w for w in at_denied.text_input if w.label == "Admin Email").input(
        "portal_user@example.com"
    )
    next(w for w in at_denied.text_input if w.label == "Admin Password").input(
        "PortalUserPass123!"
    )
    next(b for b in at_denied.button if b.label == "Admin Log In").click().run()
    assert not at_denied.exception
    assert len(at_denied.sidebar.radio) == 0
    assert any("Access denied" in err.value for err in at_denied.error)

    # Ordinary user logging in via User Login opens the User Dashboard only
    at_user = AppTest.from_file(_app_path(), default_timeout=40)
    at_user.run()
    next(w for w in at_user.text_input if w.label == "Email").input(
        "portal_user@example.com"
    )
    next(w for w in at_user.text_input if w.label == "Password").input(
        "PortalUserPass123!"
    )
    next(b for b in at_user.button if b.label == "User Log In").click().run()
    assert not at_user.exception
    assert len(at_user.sidebar.radio) > 0
    user_options = list(at_user.sidebar.radio[0].options)
    assert "Main Dashboard" in user_options
    assert "User Management" not in user_options
    assert any("User Workspace" in m.value for m in at_user.markdown)
    user_logout_ctrls = [
        b for b in at_user.button if "Log Out" in b.label or "Logout" in b.label
    ]
    assert len(user_logout_ctrls) == 1
    assert user_logout_ctrls[0].key == "user_sidebar_logout_btn"

    # Verify User sidebar Log Out button returns to login screen and clears token
    next(b for b in at_user.sidebar.button if b.key == "user_sidebar_logout_btn").click().run()
    assert not at_user.exception
    assert at_user.session_state["auth_token"] is None
    assert len(at_user.sidebar.radio) == 0
    assert any("Sign In &amp; Account Access" in m.value for m in at_user.markdown)
    assert any(b.label == "User Log In" for b in at_user.button)
