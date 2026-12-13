"""Streamlit dashboard integration tests covering all UI screens and controls."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from moodmentor.api.main import create_app
from moodmentor.dashboard.api_client import ApiClientError, MoodMentorApiClient


def _app_path() -> str:
    return str(Path(__file__).resolve().parents[2] / "src" / "moodmentor" / "dashboard" / "app.py")


def test_streamlit_app_renders_login_and_m1_preview(isolated_env) -> None:
    at = AppTest.from_file(_app_path(), default_timeout=30)
    at.run()
    assert not at.exception
    assert any("MoodMentor" in title.value for title in at.title)
    assert len(at.text_area) >= 1
    at.text_area[0].input("I feel calm and grateful today!").run()
    analyze_buttons = [b for b in at.button if "Baseline" in b.label]
    assert len(analyze_buttons) == 1
    analyze_buttons[0].click().run()
    assert not at.exception
    assert any("POSITIVE" in s.value for s in at.success)


def test_streamlit_all_authenticated_pages_render_end_to_end(
    isolated_env,
    monkeypatch,
) -> None:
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

    at = AppTest.from_file(_app_path(), default_timeout=40)
    at.run()
    assert not at.exception

    # Register via Create Account form (lookup by widget label)
    reg_email = next(w for w in at.text_input if w.label == "Email address")
    reg_pass = next(w for w in at.text_input if w.label == "Password (min 8 chars)")
    reg_email.input("ui_audit@example.com")
    reg_pass.input("AuditPassword123!")
    reg_btn = [b for b in at.button if "Create Account" in b.label][0]
    reg_btn.click().run()
    assert not at.exception

    # Authenticated sidebar navigation should now be present
    nav_radio = at.sidebar.radio[0]
    expected_pages = [
        "Main Dashboard",
        "Text Analysis",
        "Recommendations",
        "Analysis History",
        "Emotional Trends",
        "Feedback Analytics",
        "Settings & Privacy",
    ]
    assert list(nav_radio.options) == expected_pages

    # Run Text Analysis + Recommendations
    nav_radio.set_value("Text Analysis").run()
    assert not at.exception
    at.text_area[0].input("I feel stressed about deadlines today, though grateful for a helpful friend.")
    analyze_btn = [b for b in at.button if b.label == "Analyze Text"][0]
    analyze_btn.click().run()
    assert not at.exception

    # Accept first recommendation card
    acc_btns = [b for b in at.button if "Accept / Helpful" in b.label]
    assert len(acc_btns) >= 1
    acc_btns[0].click().run()
    assert not at.exception

    # Visit all remaining pages and verify zero exceptions
    for page_name in [
        "Main Dashboard",
        "Recommendations",
        "Analysis History",
        "Emotional Trends",
        "Feedback Analytics",
        "Settings & Privacy",
    ]:
        nav_radio.set_value(page_name).run()
        assert not at.exception, f"Exception on page {page_name}: {at.exception}"

    # Verify CSV & PDF export prepare buttons on Analysis History
    nav_radio.set_value("Analysis History").run()
    prep_csv = [b for b in at.button if b.label == "Prepare CSV Export"][0]
    prep_csv.click().run()
    assert not at.exception
    prep_pdf = [b for b in at.button if b.label == "Prepare PDF Export"][0]
    prep_pdf.click().run()
    assert not at.exception

    # Verify user support-ticket submission inside Feedback Analytics
    nav_radio.set_value("Feedback Analytics").run()
    assert not at.exception
    subj_input = next(w for w in at.text_input if w.label == "Subject")
    desc_input = next(w for w in at.text_area if w.label == "Description")
    subj_input.input("Sample CSV hint")
    desc_input.input("Helpful confirmation on CSV encoding behavior.")
    next(b for b in at.button if b.label == "Submit Ticket").click().run()
    assert not at.exception
    assert any("Sample CSV hint" in d.value.to_string() for d in at.dataframe)


def test_dashboard_cache_is_user_scoped_and_mutation_invalidated(monkeypatch) -> None:
    import streamlit as st

    from moodmentor.dashboard.cache import (
        cached_api_get,
        get_user_cache_scope,
        invalidate_admin_cache,
        invalidate_user_cache,
    )

    st.cache_data.clear()
    token_a = "jwt-secret-token-user-alpha"
    token_b = "jwt-secret-token-user-beta"
    scope_a = get_user_cache_scope(token_a)
    scope_b = get_user_cache_scope(token_b)

    assert scope_a != scope_b
    assert "alpha" not in scope_a and "jwt" not in scope_a

    calls = {"a": 0, "b": 0}

    def _mock_request(self: MoodMentorApiClient, method: str, path: str, **kwargs):
        assert method == "GET"
        if self.token == token_a:
            calls["a"] += 1
            return {"owner": "alpha", "count": calls["a"], "path": path}
        calls["b"] += 1
        return {"owner": "beta", "count": calls["b"], "path": path}

    monkeypatch.setattr(MoodMentorApiClient, "_request", _mock_request)

    client_a = MoodMentorApiClient(base_url="http://localhost:8000", token=token_a)
    client_b = MoodMentorApiClient(base_url="http://localhost:8000", token=token_b)

    try:
        res_a1 = cached_api_get(client_a, "/history/summary", ttl=20)
        res_b1 = cached_api_get(client_b, "/history/summary", ttl=20)
        assert res_a1["owner"] == "alpha" and res_b1["owner"] == "beta"
        assert calls == {"a": 1, "b": 1}

        # Repeated read hits user-scoped cache without new HTTP requests
        res_a2 = cached_api_get(client_a, "/history/summary", ttl=20)
        assert res_a2 == res_a1 and calls == {"a": 1, "b": 1}

        # Mutating User A's state invalidates User A only, leaving User B cached
        invalidate_user_cache(token_a)
        res_a3 = cached_api_get(client_a, "/history/summary", ttl=20)
        res_b2 = cached_api_get(client_b, "/history/summary", ttl=20)
        assert res_a3["count"] == 2
        assert res_b2["count"] == 1
        assert calls == {"a": 2, "b": 1}

        # Admin mutation with clear_user_views=True refreshes both scopes
        invalidate_admin_cache(clear_user_views=True)
        res_b3 = cached_api_get(client_b, "/history/summary", ttl=20)
        assert res_b3["count"] == 2
    finally:
        st.cache_data.clear()

