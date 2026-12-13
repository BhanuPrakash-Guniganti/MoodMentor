"""HTTP API client used by the Streamlit dashboard to communicate with FastAPI."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import httpx


@lru_cache(maxsize=4)
def _get_shared_http_client(base_url: str, timeout: float) -> httpx.Client:
    """Reuse a persistent HTTP connection pool across Streamlit reruns."""
    return httpx.Client(base_url=base_url, timeout=timeout)


class ApiClientError(Exception):
    """Raised when the FastAPI backend returns an error or is unreachable."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class MoodMentorApiClient:
    """Thin synchronous client wrapping MoodMentor REST endpoints."""

    def __init__(self, base_url: str, token: str | None = None, timeout: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        merged_headers = {**self._headers(), **headers}
        try:
            client = _get_shared_http_client(self.base_url, self.timeout)
            resp = client.request(method, path, headers=merged_headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiClientError(
                "MoodMentor API timed out while processing (the emotion model may still be "
                "warming up). Please try again in a few seconds."
            ) from exc
        except httpx.HTTPError as exc:
            raise ApiClientError(
                f"Cannot reach MoodMentor API at {self.base_url}. Ensure uvicorn is running."
            ) from exc

        if resp.status_code >= 400:
            detail = f"Request failed ({resp.status_code})."
            try:
                body = resp.json()
                detail = str(body.get("detail") or body.get("message") or detail)
            except Exception:
                pass
            raise ApiClientError(detail, status_code=resp.status_code)

        content_type = resp.headers.get("content-type", "")
        if "application/json" in content_type:
            return resp.json()
        return resp.content

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def register(
        self,
        email: str,
        password: str,
        consent_store_text: bool,
        consent_analytics: bool,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/register",
            json={
                "email": email,
                "password": password,
                "consent_store_text": consent_store_text,
                "consent_analytics": consent_analytics,
            },
        )

    def login(self, email: str, password: str) -> dict[str, Any]:
        return self._request("POST", "/auth/login", json={"email": email, "password": password})

    def logout(self) -> dict[str, Any]:
        return self._request("POST", "/auth/logout")

    def me(self) -> dict[str, Any]:
        return self._request("GET", "/auth/me")

    def update_preferences(
        self,
        *,
        consent_store_text: bool | None = None,
        consent_analytics: bool | None = None,
        preferred_categories: list[str] | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "PATCH",
            "/auth/preferences",
            json={
                "consent_store_text": consent_store_text,
                "consent_analytics": consent_analytics,
                "preferred_categories": preferred_categories,
            },
        )

    def delete_account(self) -> dict[str, Any]:
        return self._request("DELETE", "/account")

    def change_password(self, current_password: str, new_password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/change-password",
            json={"current_password": current_password, "new_password": new_password},
        )

    def analyze_text(
        self,
        *,
        text: str,
        model: str = "distilbert",
        save_history: bool = True,
        source_type: str = "text",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/analyze",
            json={
                "text": text,
                "model": model,
                "save_history": save_history,
                "source_type": source_type,
            },
        )

    def analyze_upload(
        self,
        *,
        filename: str,
        file_bytes: bytes,
        model: str = "distilbert",
        text_column: str = "text",
        save_history: bool = True,
        split_txt_lines: bool = True,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/analyze/upload",
            files={"file": (filename, file_bytes)},
            data={
                "model": model,
                "text_column": text_column,
                "save_history": str(save_history).lower(),
                "split_txt_lines": str(split_txt_lines).lower(),
            },
        )

    def generate_recommendations(
        self,
        *,
        analysis_id: str | None = None,
        emotions: dict[str, float] | None = None,
        sentiment_label: str = "neutral",
        intensity_level: str = "undetermined",
        is_low_confidence: bool = False,
        max_recommendations: int = 3,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/recommend",
            json={
                "analysis_id": analysis_id,
                "emotions": emotions,
                "sentiment_label": sentiment_label,
                "intensity_level": intensity_level,
                "is_low_confidence": is_low_confidence,
                "max_recommendations": max_recommendations,
            },
        )

    def list_recommendations(self, limit: int = 50) -> dict[str, Any]:
        return self._request("GET", "/recommend", params={"limit": limit})

    def recommendation_summary(self) -> dict[str, Any]:
        return self._request("GET", "/recommend/summary")

    def submit_feedback(
        self,
        recommendation_id: str,
        status: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/recommend/{recommendation_id}/feedback",
            json={"status": status, "comment": comment},
        )

    def submit_support_ticket(
        self,
        *,
        category: str,
        subject: str,
        description: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/feedback",
            json={
                "category": category,
                "subject": subject,
                "description": description,
            },
        )

    def list_support_tickets(self) -> list[dict[str, Any]]:
        return self._request("GET", "/feedback")

    def get_history(self, **params: Any) -> dict[str, Any]:
        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/history", params=clean_params)

    def get_trends(self, **params: Any) -> dict[str, Any]:
        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/history/trends", params=clean_params)

    def delete_analysis(self, analysis_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/history/{analysis_id}")

    def download_csv(self, **params: Any) -> bytes:
        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/history/export/csv", params=clean_params)

    def download_pdf(self, **params: Any) -> bytes:
        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/history/export/pdf", params=clean_params)

    # --- Admin Panel API methods ---

    def admin_dashboard(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/dashboard", params=clean)

    def admin_list_users(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/users", params=clean)

    def admin_get_user(self, user_id: str) -> dict[str, Any]:
        return self._request("GET", f"/admin/users/{user_id}")

    def admin_update_user_status(self, user_id: str, account_status: str) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/admin/users/{user_id}/status",
            json={"account_status": account_status},
        )

    def admin_delete_user(self, user_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/admin/users/{user_id}")

    def admin_emotion_analytics(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/analytics/emotions", params=clean)

    def admin_list_recommendations(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/recommendations", params=clean)

    def admin_create_recommendation(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/admin/recommendations", json=payload)

    def admin_update_recommendation(self, catalog_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/admin/recommendations/{catalog_id}", json=payload)

    def admin_delete_recommendation(self, catalog_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/admin/recommendations/{catalog_id}")

    def admin_list_feedback(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/feedback", params=clean)

    def admin_update_feedback(self, feedback_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/admin/feedback/{feedback_id}", json=payload)

    def admin_models(self) -> dict[str, Any]:
        return self._request("GET", "/admin/models")

    def admin_download_csv(self, **params: Any) -> bytes:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/reports/export/csv", params=clean)

    def admin_download_pdf(self, **params: Any) -> bytes:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/reports/export/pdf", params=clean)

    def admin_system_health(self) -> dict[str, Any]:
        return self._request("GET", "/admin/system/health")

    def admin_audit_logs(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/system/audit-logs", params=clean)

    def admin_security_events(self, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/admin/system/security-events", params=clean)

    def admin_change_password(self, current_password: str, new_password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/admin/profile/change-password",
            json={"current_password": current_password, "new_password": new_password},
        )

