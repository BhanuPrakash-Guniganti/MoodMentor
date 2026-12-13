"""Pydantic request and response schemas for the MoodMentor FastAPI backend."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str


class HealthResponse(BaseModel):
    """System health check response."""

    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    database_connected: bool
    default_model: str
    demo_mode_enabled: bool


# --- Auth & Preferences ---


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    consent_store_text: bool = False
    consent_analytics: bool = True
    preferred_categories: list[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    created_at: datetime
    consent_store_text: bool
    consent_analytics: bool
    preferred_categories: list[str]
    account_status: str
    role: Literal["user", "admin"] = "user"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse | None = None


class UpdatePreferencesRequest(BaseModel):
    consent_store_text: bool | None = None
    consent_analytics: bool | None = None
    preferred_categories: list[str] | None = None


# --- Analysis ---


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1)
    model: Literal["distilbert", "bert"] = "distilbert"
    save_history: bool = True
    source_type: Literal["text", "txt", "csv", "api"] = "api"


class SentimentBlock(BaseModel):
    label: Literal["positive", "negative", "neutral"]
    positive: float
    negative: float
    neutral: float
    compound: float


class EmotionBlock(BaseModel):
    label: str
    confidence: float
    above_threshold: bool = True


class IntensityBlock(BaseModel):
    level: Literal["low", "moderate", "high", "undetermined"]
    score: float
    method: str
    disclaimer: str


class ModelInfoBlock(BaseModel):
    name: str
    version: str


class PreprocessingSummaryBlock(BaseModel):
    cleaned_text: str
    tokens: list[str]
    filtered_tokens: list[str]
    lemmatized_text: str


class AnalyzeResponse(BaseModel):
    analysis_id: str
    sentiment: SentimentBlock
    emotions: list[EmotionBlock]
    all_emotion_scores: dict[str, float]
    is_low_confidence: bool
    confidence_note: str
    intensity: IntensityBlock
    model: ModelInfoBlock
    preprocessing: PreprocessingSummaryBlock
    recommendations_available: bool = True
    saved_to_history: bool = False
    text_stored: bool = False
    created_at: datetime
    status: str


class BatchAnalyzeResponse(BaseModel):
    items: list[AnalyzeResponse]
    skipped_rows: list[dict[str, Any]]
    total_rows: int
    valid_count: int
    skipped_count: int
    warnings: list[str]


# --- Recommendations & Feedback ---


class RecommendRequest(BaseModel):
    analysis_id: str | None = None
    emotions: dict[str, float] | None = None
    sentiment_label: Literal["positive", "negative", "neutral"] = "neutral"
    intensity_level: Literal["low", "moderate", "high", "undetermined"] = "undetermined"
    is_low_confidence: bool = False
    max_recommendations: int = Field(default=3, ge=1, le=5)


class RecommendationCard(BaseModel):
    recommendation_id: str
    analysis_id: str | None = None
    catalog_id: str
    title: str
    description: str
    category: str
    reason: str
    optional_action: str
    feedback_status: Literal["pending", "accepted", "rejected"] = "pending"
    disclaimer: str
    created_at: datetime | None = None


class RecommendResponse(BaseModel):
    recommendations: list[RecommendationCard]


class FeedbackRequest(BaseModel):
    status: Literal["accepted", "rejected"]
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    feedback_id: str
    recommendation_id: str
    status: Literal["accepted", "rejected"]
    comment: str | None = None
    created_at: datetime


class FeedbackSummaryResponse(BaseModel):
    accepted: int
    rejected: int
    total: int
    acceptance_rate_pct: float


# --- History & Trends ---


class HistoryItem(BaseModel):
    analysis_id: str
    entry_id: str | None
    source_type: str
    text_stored: bool
    text_preview: str | None = None
    sentiment: SentimentBlock
    emotions: list[EmotionBlock]
    all_emotion_scores: dict[str, float]
    intensity: dict[str, Any] | None = None
    is_low_confidence: bool
    model: ModelInfoBlock
    created_at: datetime


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    total: int
    limit: int
    offset: int


class TrendsResponse(BaseModel):
    total_analyses: int
    sentiment_counts: dict[str, int]
    emotion_counts: dict[str, int]
    timeline: list[dict[str, Any]]
    feedback_summary: FeedbackSummaryResponse

