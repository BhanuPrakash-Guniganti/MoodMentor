"""Pydantic schemas for MoodMentor Admin Panel APIs and support tickets."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class AdminDashboardResponse(BaseModel):
    total_users: int
    active_users: int
    inactive_or_suspended_users: int
    total_analyses: int
    total_recommendations: int
    total_feedback: int
    sentiment_counts: dict[str, int]
    ekman_emotion_counts: dict[str, int]
    extra_emotion_counts: dict[str, int]
    registration_trend: list[dict[str, Any]]
    daily_activity: list[dict[str, Any]]
    weekly_activity: list[dict[str, Any]]
    monthly_activity: list[dict[str, Any]]
    recommendation_category_counts: dict[str, int]
    feedback_status_counts: dict[str, int]
    feedback_rating_counts: dict[str, int]
    source_type_counts: dict[str, int]


class AdminUserItem(BaseModel):
    id: str
    email: EmailStr
    role: str
    account_status: str
    created_at: datetime
    consent_store_text: bool
    consent_analytics: bool
    analysis_count: int


class AdminUserListResponse(BaseModel):
    items: list[AdminUserItem]
    total: int
    limit: int
    offset: int


class AdminUserDetailResponse(BaseModel):
    id: str
    email: EmailStr
    role: str
    account_status: str
    created_at: datetime
    consent_store_text: bool
    consent_analytics: bool
    preferred_categories: list[str]
    analysis_count: int
    recommendation_count: int
    feedback_count: int
    sentiment_counts: dict[str, int]


class UpdateUserStatusRequest(BaseModel):
    account_status: Literal["active", "inactive", "suspended"]


class AdminEmotionAnalyticsResponse(BaseModel):
    total_analyses: int
    sentiment_counts: dict[str, int]
    sentiment_percentages: dict[str, float]
    ekman_emotion_counts: dict[str, int]
    extra_emotion_counts: dict[str, int]
    model_usage_counts: dict[str, int]
    daily_trends: list[dict[str, Any]]
    monthly_trends: list[dict[str, Any]]


class ManagedRecommendationSchema(BaseModel):
    id: str
    catalog_id: str
    title: str
    description: str
    category: str
    optional_action: str
    target_emotions: list[str]
    target_sentiments: list[str]
    min_intensity: str
    is_active: bool
    is_safety_critical: bool
    created_at: datetime
    updated_at: datetime


class ManagedRecommendationListResponse(BaseModel):
    items: list[ManagedRecommendationSchema]


class CreateManagedRecommendationRequest(BaseModel):
    catalog_id: str = Field(min_length=3, max_length=64)
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=10, max_length=2000)
    category: str
    optional_action: str = Field(min_length=5, max_length=1000)
    target_emotions: list[str] = Field(min_length=1)
    target_sentiments: list[str] = Field(min_length=1)
    min_intensity: Literal["low", "moderate", "high"] = "low"
    is_active: bool = True


class UpdateManagedRecommendationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=10, max_length=2000)
    category: str | None = None
    optional_action: str | None = Field(default=None, min_length=5, max_length=1000)
    target_emotions: list[str] | None = None
    target_sentiments: list[str] | None = None
    min_intensity: Literal["low", "moderate", "high"] | None = None
    is_active: bool | None = None


class CreateSupportTicketRequest(BaseModel):
    category: Literal[
        "incorrect_emotion_detection",
        "irrelevant_recommendation",
        "recommendation_quality",
        "application_bug",
        "file_upload_issue",
        "general_suggestion",
        "other",
    ]
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=2000)


class SupportTicketResponse(BaseModel):
    id: str
    category: str
    subject: str
    description: str
    status: str
    admin_note: str | None = None
    created_at: datetime


class AdminFeedbackItem(BaseModel):
    id: str
    feedback_type: str
    user_id: str
    recommendation_id: str | None = None
    catalog_id: str | None = None
    category: str
    rating: str | None = None
    subject: str
    comment: str | None = None
    status: str
    admin_note: str | None = None
    reviewed_by_id: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class AdminFeedbackListResponse(BaseModel):
    items: list[AdminFeedbackItem]
    total: int
    limit: int
    offset: int


class UpdateAdminFeedbackRequest(BaseModel):
    status: Literal["pending", "under_review", "resolved", "rejected"]
    category: str | None = None
    admin_note: str | None = Field(default=None, max_length=2000)


class AdminAuditLogItem(BaseModel):
    id: str
    actor_user_id: str | None = None
    actor_email: str
    action: str
    target_type: str
    target_id: str | None = None
    details: dict[str, Any]
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogItem]
    total: int
    limit: int
    offset: int


class AdminSecurityEventItem(BaseModel):
    id: str
    event_type: str
    severity: str
    actor_email: str | None = None
    detail: str
    metadata_json: dict[str, Any]
    created_at: datetime


class AdminSecurityEventListResponse(BaseModel):
    items: list[AdminSecurityEventItem]
    total: int
    limit: int
    offset: int


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)
