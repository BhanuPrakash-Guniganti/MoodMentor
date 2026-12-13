"""Protected FastAPI routes for the MoodMentor Admin Panel."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from moodmentor.admin.service import AdminService
from moodmentor.api.admin_schemas import (
    AdminAuditLogItem,
    AdminAuditLogListResponse,
    AdminDashboardResponse,
    AdminEmotionAnalyticsResponse,
    AdminFeedbackItem,
    AdminFeedbackListResponse,
    AdminSecurityEventItem,
    AdminSecurityEventListResponse,
    AdminUserDetailResponse,
    AdminUserItem,
    AdminUserListResponse,
    ChangePasswordRequest,
    CreateManagedRecommendationRequest,
    ManagedRecommendationListResponse,
    ManagedRecommendationSchema,
    UpdateAdminFeedbackRequest,
    UpdateManagedRecommendationRequest,
    UpdateUserStatusRequest,
)
from moodmentor.api.dependencies import get_current_admin
from moodmentor.api.schemas import MessageResponse
from moodmentor.authentication.auth_service import AuthService
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import ManagedRecommendation, User
from moodmentor.database.repositories import AuditAndSecurityRepository

router = APIRouter(prefix="/admin", tags=["Admin Panel"])


def _to_managed_rec_schema(rec: ManagedRecommendation) -> ManagedRecommendationSchema:
    return ManagedRecommendationSchema(
        id=rec.id,
        catalog_id=rec.catalog_id,
        title=rec.title,
        description=rec.description,
        category=rec.category,
        optional_action=rec.optional_action,
        target_emotions=list(rec.target_emotions or []),
        target_sentiments=list(rec.target_sentiments or []),
        min_intensity=rec.min_intensity,
        is_active=rec.is_active,
        is_safety_critical=rec.is_safety_critical,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


# ------------------------------------------------------------------
# Dashboard Overview
# ------------------------------------------------------------------


@router.get("/dashboard", response_model=AdminDashboardResponse, summary="Get admin dashboard overview")
def admin_dashboard(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminDashboardResponse:
    summary = AdminService(db).get_dashboard_summary(start_date=start_date, end_date=end_date)
    return AdminDashboardResponse(**summary)


# ------------------------------------------------------------------
# User Management
# ------------------------------------------------------------------


@router.get("/users", response_model=AdminUserListResponse, summary="List registered users")
def admin_list_users(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    role: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminUserListResponse:
    items, total = AdminService(db).list_users(
        search=search,
        status=status_filter,
        role=role,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )
    return AdminUserListResponse(
        items=[AdminUserItem(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse, summary="Get user aggregate profile")
def admin_get_user(
    user_id: str,
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminUserDetailResponse:
    detail = AdminService(db).get_user_detail(user_id)
    return AdminUserDetailResponse(**detail)


@router.patch(
    "/users/{user_id}/status",
    response_model=MessageResponse,
    summary="Activate, deactivate, or suspend a user account",
)
def admin_update_user_status(
    user_id: str,
    payload: UpdateUserStatusRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    updated = AdminService(db).update_user_status(
        admin_user=admin,
        target_user_id=user_id,
        new_status=payload.account_status,
    )
    return MessageResponse(
        message=f"Account '{updated.email}' status updated to '{updated.account_status}'."
    )


@router.delete(
    "/users/{user_id}",
    response_model=MessageResponse,
    summary="Delete a user account (protecting last active admin)",
)
def admin_delete_user(
    user_id: str,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    AdminService(db).delete_user_by_admin(admin_user=admin, target_user_id=user_id)
    return MessageResponse(message="User account deleted.")


# ------------------------------------------------------------------
# Emotion Analytics & Monitoring (Aggregated, Anonymized)
# ------------------------------------------------------------------


@router.get(
    "/analytics/emotions",
    response_model=AdminEmotionAnalyticsResponse,
    summary="Get anonymized aggregate emotion analytics",
)
def admin_emotion_analytics(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    emotion: str | None = Query(default=None),
    model: str | None = Query(default=None),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminEmotionAnalyticsResponse:
    data = AdminService(db).get_emotion_analytics(
        start_date=start_date,
        end_date=end_date,
        sentiment=sentiment,
        emotion=emotion,
        model_name=model,
    )
    return AdminEmotionAnalyticsResponse(**data)


@router.get("/analytics/sentiment", summary="Get aggregate sentiment breakdown")
def admin_sentiment_analytics(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    data = AdminService(db).get_emotion_analytics(start_date=start_date, end_date=end_date)
    return {
        "total_analyses": data["total_analyses"],
        "sentiment_counts": data["sentiment_counts"],
        "sentiment_percentages": data["sentiment_percentages"],
    }


@router.get("/analytics/activity", summary="Get daily and monthly analysis activity")
def admin_activity_analytics(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    data = AdminService(db).get_emotion_analytics(start_date=start_date, end_date=end_date)
    return {
        "total_analyses": data["total_analyses"],
        "daily_trends": data["daily_trends"],
        "monthly_trends": data["monthly_trends"],
        "model_usage_counts": data["model_usage_counts"],
    }


# ------------------------------------------------------------------
# Recommendation Catalog Management
# ------------------------------------------------------------------


@router.get(
    "/recommendations",
    response_model=ManagedRecommendationListResponse,
    summary="List managed well-being recommendations",
)
def admin_list_recommendations(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> ManagedRecommendationListResponse:
    rows = AdminService(db).list_managed_recommendations(
        search=search,
        category=category,
        is_active=is_active,
    )
    return ManagedRecommendationListResponse(items=[_to_managed_rec_schema(r) for r in rows])


@router.post(
    "/recommendations",
    response_model=ManagedRecommendationSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new well-being recommendation",
)
def admin_create_recommendation(
    payload: CreateManagedRecommendationRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> ManagedRecommendationSchema:
    rec = AdminService(db).create_managed_recommendation(
        admin_user=admin,
        catalog_id=payload.catalog_id,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        optional_action=payload.optional_action,
        target_emotions=payload.target_emotions,
        target_sentiments=payload.target_sentiments,
        min_intensity=payload.min_intensity,
        is_active=payload.is_active,
    )
    return _to_managed_rec_schema(rec)


@router.patch(
    "/recommendations/{catalog_id}",
    response_model=ManagedRecommendationSchema,
    summary="Edit or activate/deactivate a managed recommendation",
)
def admin_update_recommendation(
    catalog_id: str,
    payload: UpdateManagedRecommendationRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> ManagedRecommendationSchema:
    rec = AdminService(db).update_managed_recommendation(
        admin_user=admin,
        catalog_id=catalog_id,
        updates=payload.model_dump(exclude_unset=True),
    )
    return _to_managed_rec_schema(rec)


@router.delete(
    "/recommendations/{catalog_id}",
    response_model=MessageResponse,
    summary="Delete a non-safety-critical managed recommendation",
)
def admin_delete_recommendation(
    catalog_id: str,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    AdminService(db).delete_managed_recommendation(admin_user=admin, catalog_id=catalog_id)
    return MessageResponse(message=f"Recommendation '{catalog_id}' deleted.")


# ------------------------------------------------------------------
# Feedback & Complaint Management
# ------------------------------------------------------------------


@router.get(
    "/feedback",
    response_model=AdminFeedbackListResponse,
    summary="List recommendation feedback and user complaints",
)
def admin_list_feedback(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    feedback_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminFeedbackListResponse:
    items, total = AdminService(db).list_admin_feedback(
        search=search,
        category=category,
        status=status_filter,
        feedback_type=feedback_type,
        limit=limit,
        offset=offset,
    )
    return AdminFeedbackListResponse(
        items=[AdminFeedbackItem(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/feedback/{feedback_id}",
    summary="Update feedback review status and resolution note",
)
def admin_update_feedback(
    feedback_id: str,
    payload: UpdateAdminFeedbackRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    return AdminService(db).update_feedback_status(
        admin_user=admin,
        feedback_id=feedback_id,
        status=payload.status,
        category=payload.category,
        admin_note=payload.admin_note,
    )


# ------------------------------------------------------------------
# AI Model Monitoring (Read-Only)
# ------------------------------------------------------------------


@router.get("/models", summary="Get AI model availability and runtime monitoring info")
def admin_models(
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    return AdminService(db).get_model_monitoring()


@router.get("/models/evaluations", summary="Get preserved BERT and DistilBERT evaluation reports")
def admin_model_evaluations(
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    return AdminService(db).get_model_evaluations()


# ------------------------------------------------------------------
# Reports & Exports (Anonymized)
# ------------------------------------------------------------------


@router.get("/reports/export/csv", summary="Export anonymized admin analytics report as CSV")
def admin_export_csv(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> Response:
    from moodmentor.reports.admin_export import export_admin_summary_to_csv

    svc = AdminService(db)
    dashboard = svc.get_dashboard_summary(start_date=start_date, end_date=end_date)
    evaluations = svc.get_model_evaluations()
    csv_bytes = export_admin_summary_to_csv(dashboard, evaluations)
    AuditAndSecurityRepository(db).record_audit(
        actor_user_id=admin.id,
        actor_email=admin.email,
        action="admin_report_exported",
        target_type="report",
        target_id="csv",
        details={"format": "csv"},
    )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="moodmentor_admin_report.csv"'},
    )


@router.get("/reports/export/pdf", summary="Export anonymized admin analytics report as PDF")
def admin_export_pdf(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> Response:
    from moodmentor.reports.admin_export import export_admin_summary_to_pdf

    svc = AdminService(db)
    dashboard = svc.get_dashboard_summary(start_date=start_date, end_date=end_date)
    evaluations = svc.get_model_evaluations()
    pdf_bytes = export_admin_summary_to_pdf(dashboard, evaluations, admin_email=admin.email)
    AuditAndSecurityRepository(db).record_audit(
        actor_user_id=admin.id,
        actor_email=admin.email,
        action="admin_report_exported",
        target_type="report",
        target_id="pdf",
        details={"format": "pdf"},
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="moodmentor_admin_report.pdf"'},
    )


# ------------------------------------------------------------------
# Security, System Health & Audit Logs
# ------------------------------------------------------------------


@router.get("/system/health", summary="Get system health, models, and security counters")
def admin_system_health(
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    return AdminService(db).get_system_health()


@router.get(
    "/system/audit-logs",
    response_model=AdminAuditLogListResponse,
    summary="View immutable administrative audit logs",
)
def admin_audit_logs(
    action: str | None = Query(default=None),
    target_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminAuditLogListResponse:
    rows, total = AdminService(db).list_audit_logs(
        action=action,
        target_type=target_type,
        limit=limit,
        offset=offset,
    )
    return AdminAuditLogListResponse(
        items=[
            AdminAuditLogItem(
                id=r.id,
                actor_user_id=r.actor_user_id,
                actor_email=r.actor_email,
                action=r.action,
                target_type=r.target_type,
                target_id=r.target_id,
                details=dict(r.details or {}),
                created_at=r.created_at,
            )
            for r in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/system/security-events",
    response_model=AdminSecurityEventListResponse,
    summary="View non-sensitive security and file-error events",
)
def admin_security_events(
    event_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> AdminSecurityEventListResponse:
    rows, total = AdminService(db).list_security_events(
        event_type=event_type,
        limit=limit,
        offset=offset,
    )
    return AdminSecurityEventListResponse(
        items=[
            AdminSecurityEventItem(
                id=r.id,
                event_type=r.event_type,
                severity=r.severity,
                actor_email=r.actor_email,
                detail=r.detail,
                metadata_json=dict(r.metadata_json or {}),
                created_at=r.created_at,
            )
            for r in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


# ------------------------------------------------------------------
# Admin Profile & Password Change
# ------------------------------------------------------------------


@router.post(
    "/profile/change-password",
    response_model=MessageResponse,
    summary="Securely change the authenticated administrator's password",
)
def admin_change_password(
    payload: ChangePasswordRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    AuthService(db).change_password(
        admin,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return MessageResponse(message="Password updated successfully.")
