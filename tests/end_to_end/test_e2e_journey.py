"""End-to-end tests covering the complete MoodMentor user journey and failure modes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from moodmentor.api.dependencies import RATE_LIMITER
from moodmentor.config import reset_settings_cache


def test_complete_user_journey_and_edge_cases(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise steps 1-16 of the MoodMentor user journey plus failure modes."""
    # 1. Health check
    health = api_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # 2. Register a user with explicit storage consent enabled for preview testing
    reg = api_client.post(
        "/auth/register",
        json={
            "email": "e2e_user@example.com",
            "password": "E2EStrongPassword123!",
            "consent_store_text": True,
            "consent_analytics": True,
            "preferred_categories": ["breathing", "journaling"],
        },
    )
    assert reg.status_code == 201

    # 3. Log in (and verify invalid credentials fail)
    bad_login = api_client.post(
        "/auth/login",
        json={"email": "e2e_user@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    login = api_client.post(
        "/auth/login",
        json={"email": "e2e_user@example.com", "password": "E2EStrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4-9. Submit journal entry (uses real NLTK/spaCy/VADER and real DistilBERT if cached/online)
    try:
        analyze = api_client.post(
            "/analyze",
            json={
                "text": "I feel deeply stressed and anxious about all my deadlines this week.",
                "model": "distilbert",
                "save_history": True,
                "source_type": "text",
            },
            headers=headers,
        )
    except Exception as exc:  # pragma: no cover
        pytest.fail(f"Unexpected exception during /analyze: {exc}")

    if analyze.status_code == 503:
        pytest.skip("Emotion transformer model weights are unavailable offline in this environment.")

    assert analyze.status_code == 200, analyze.text
    analysis_data = analyze.json()
    analysis_id = analysis_data["analysis_id"]
    assert analysis_data["sentiment"]["label"] == "negative"
    assert len(analysis_data["emotions"]) >= 1
    assert analysis_data["preprocessing"]["lemmatized_text"]

    # 10-11. Generate recommendations and accept/reject one
    recs = api_client.post(
        "/recommend",
        json={"analysis_id": analysis_id, "max_recommendations": 2},
        headers=headers,
    )
    assert recs.status_code == 200
    rec_items = recs.json()["recommendations"]
    assert len(rec_items) >= 1

    fb = api_client.post(
        f"/recommend/{rec_items[0]['recommendation_id']}/feedback",
        json={"status": "accepted", "comment": "Very calming"},
        headers=headers,
    )
    assert fb.status_code == 200

    # 12-13. Verify saved history and emotional trends
    history = api_client.get("/history", headers=headers)
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert "stressed" in (history.json()["items"][0]["text_preview"] or "")

    trends = api_client.get("/history/trends", headers=headers)
    assert trends.status_code == 200
    assert trends.json()["total_analyses"] == 1
    assert trends.json()["feedback_summary"]["accepted"] == 1

    # 14. Export CSV and PDF reports
    csv_res = api_client.get("/history/export/csv", headers=headers)
    assert csv_res.status_code == 200
    assert b"analysis_id" in csv_res.content

    pdf_res = api_client.get("/history/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 15-16. Delete analysis and verify it is no longer available
    del_res = api_client.delete(f"/history/{analysis_id}", headers=headers)
    assert del_res.status_code == 200
    assert api_client.get("/history", headers=headers).json()["total"] == 0

    # Malformed CSV upload test
    malformed = api_client.post(
        "/analyze/upload",
        files={"file": ("bad.csv", b"wrong_col\nhello\n", "text/csv")},
        data={"model": "distilbert", "text_column": "text"},
        headers=headers,
    )
    assert malformed.status_code == 422

    # Rate limit enforcement test
    monkeypatch.setenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "2")
    reset_settings_cache()
    RATE_LIMITER.reset()
    assert api_client.get("/auth/me", headers=headers).status_code == 200
    assert api_client.post("/analyze", json={"text": "   "}, headers=headers).status_code == 422
    assert api_client.post("/analyze", json={"text": "   "}, headers=headers).status_code == 422
    limited = api_client.post("/analyze", json={"text": "   "}, headers=headers)
    assert limited.status_code == 429

