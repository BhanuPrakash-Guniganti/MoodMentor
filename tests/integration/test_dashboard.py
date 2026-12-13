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
