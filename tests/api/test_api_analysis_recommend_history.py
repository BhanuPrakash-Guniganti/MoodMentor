"""API tests for /health, /analyze, /recommend, /history, exports, and error cases."""

from __future__ import annotations

from fastapi.testclient import TestClient

from moodmentor.emotion.base_classifier import EmotionPrediction, EmotionResult
from moodmentor.emotion.intensity import IntensityEstimate


def _mock_emotions(monkeypatch) -> None:
    def _fake_single(text: str, model_name: str = "distilbert", **_kwargs):
        is_pos = "happy" in text.lower() or "grateful" in text.lower()
        label = "joy" if is_pos else "fear"
        return EmotionResult(
            emotions=[EmotionPrediction(label=label, confidence=0.84, above_threshold=True)],
            all_scores={label: 0.84, "neutral": 0.08},
            primary_emotion=label,
            is_low_confidence=False,
            intensity=IntensityEstimate(level="moderate", score=0.72),
            model_name=model_name,  # type: ignore[arg-type]
            model_id="mock-model",
            model_version="test-1.0",
            is_multi_label=True,
            duration_ms=2.0,
        )

    def _fake_batch(texts: list[str], model_name: str = "distilbert", **_kwargs):
        return [_fake_single(t, model_name=model_name) for t in texts]

    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions", _fake_single)
    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions_batch", _fake_batch)


def _auth_header(client: TestClient, email: str = "api@example.com", store_text: bool = False) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "consent_store_text": store_text,
            "consent_analytics": True,
        },
    )
    login = client.post("/auth/login", json={"email": email, "password": "Password123!"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_health_endpoint(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True


def test_analyze_recommend_feedback_history_and_exports(api_client: TestClient, monkeypatch) -> None:
    _mock_emotions(monkeypatch)
    headers = _auth_header(api_client, store_text=False)

    # Empty text rejected
    empty_resp = api_client.post("/analyze", json={"text": "   "}, headers=headers)
    assert empty_resp.status_code == 422

    # Valid analysis without storing original text (privacy default)
    resp1 = api_client.post(
        "/analyze",
        json={"text": "I feel terrible, stressed, and discouraged by work deadlines.", "model": "distilbert", "save_history": True},
        headers=headers,
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["saved_to_history"] is True
    assert data1["text_stored"] is False
    assert data1["sentiment"]["label"] == "negative"
    assert data1["emotions"][0]["label"] == "fear"

    # Ephemeral analysis (save_history=False)
    resp_eph = api_client.post(
        "/analyze",
        json={"text": "I am very happy today!", "model": "bert", "save_history": False},
        headers=headers,
    )
    assert resp_eph.status_code == 200
    assert resp_eph.json()["saved_to_history"] is False

    # Recommend & submit feedback
    rec_resp = api_client.post(
        "/recommend",
        json={"analysis_id": data1["analysis_id"]},
        headers=headers,
    )
    assert rec_resp.status_code == 200
    recs = rec_resp.json()["recommendations"]
    assert len(recs) >= 1

    fb_resp = api_client.post(
        f"/recommend/{recs[0]['recommendation_id']}/feedback",
        json={"status": "accepted", "comment": "Helpful pause"},
        headers=headers,
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["status"] == "accepted"

    summary_resp = api_client.get("/recommend/summary", headers=headers)
    assert summary_resp.status_code == 200
    assert summary_resp.json()["accepted"] == 1

    # History excludes ephemeral entry and redacts original text
    hist = api_client.get("/history", headers=headers)
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert hist.json()["items"][0]["text_preview"] is None

    # Trends
    trends = api_client.get("/history/trends", headers=headers)
    assert trends.status_code == 200
    assert trends.json()["total_analyses"] == 1

    # CSV and PDF exports
    csv_resp = api_client.get("/history/export/csv", headers=headers)
    assert csv_resp.status_code == 200
    assert b"analysis_id" in csv_resp.content

    pdf_resp = api_client.get("/history/export/pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # Delete history entry
    del_resp = api_client.delete(f"/history/{data1['analysis_id']}", headers=headers)
    assert del_resp.status_code == 200
    assert api_client.get("/history", headers=headers).json()["total"] == 0


def test_batch_csv_upload_endpoint(api_client: TestClient, monkeypatch) -> None:
    _mock_emotions(monkeypatch)
    headers = _auth_header(api_client, email="batch@example.com", store_text=True)

    csv_content = b"id,text\n1,I feel happy today!\n2,   \n3,Stressed about exams.\n"
    resp = api_client.post(
        "/analyze/upload",
        files={"file": ("sample.csv", csv_content, "text/csv")},
        data={"model": "distilbert", "text_column": "text", "save_history": "true"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["valid_count"] == 2
    assert body["skipped_count"] == 1
    assert len(body["items"]) == 2


def test_csv_formula_sanitization_and_pdf_email_xml_escape() -> None:
    from moodmentor.reports.csv_export import export_analyses_to_csv
    from moodmentor.reports.pdf_export import export_analyses_to_pdf

    rows = [
        {
            "analysis_id": "a1",
            "created_at": "2026-12-11T10:00:00Z",
            "source_type": "text",
            "sentiment": {"label": "neutral", "positive": 0.0, "negative": 0.0, "neutral": 1.0, "compound": 0.0},
            "emotions": [{"label": "joy", "confidence": 0.75}],
            "intensity": {"level": "moderate", "score": 0.5},
            "model": {"name": "distilbert", "version": "1.0"},
            "text_preview": "=CMD|'/C calc'!A0",
        }
    ]
    csv_out = export_analyses_to_csv(rows).decode("utf-8-sig")
    assert "'=CMD" in csv_out

    pdf_out = export_analyses_to_pdf(rows, user_email="alice&bob<1>@example.com")
    assert pdf_out.startswith(b"%PDF")


def test_database_unavailable_and_model_unavailable_return_503(
    api_client: TestClient,
    monkeypatch,
) -> None:
    from moodmentor.exceptions import ModelUnavailableError

    headers = _auth_header(api_client, email="err503@example.com")

    def _raise_model(*_args, **_kwargs):
        raise ModelUnavailableError("Test model unavailable")

    monkeypatch.setattr("moodmentor.api.routes.analyze.predict_emotions", _raise_model)
    model_resp = api_client.post(
        "/analyze",
        json={"text": "Testing model unavailability error path.", "model": "distilbert"},
        headers=headers,
    )
    assert model_resp.status_code == 503
    assert model_resp.json()["error"] == "model_unavailable"

    # Simulate database outage via unreachable PostgreSQL URL
    from moodmentor.config import reset_settings_cache
    from moodmentor.database.connection import reset_engine_cache

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://bad:bad@127.0.0.1:59999/nonexistent")
    reset_settings_cache()
    reset_engine_cache()

    health_resp = api_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "degraded"
    assert health_resp.json()["database_connected"] is False

    login_err = api_client.post(
        "/auth/login",
        json={"email": "err503@example.com", "password": "Password123!"},
    )
    assert login_err.status_code == 503
    assert login_err.json()["error"] == "database_unavailable"

