"""SQLAlchemy ORM models for MoodMentor PostgreSQL persistence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Declarative base for all MoodMentor ORM models."""


class User(Base):
    """Registered MoodMentor user with consent preferences."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    consent_store_text: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    consent_analytics: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    preferred_categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    account_status: Mapped[str] = mapped_column(String(32), default="active", server_default="active", nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="user", server_default="user", index=True, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    journal_entries: Mapped[list[JournalEntry]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    emotion_logs: Mapped[list[EmotionLog]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    recommendations: Mapped[list[Recommendation]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    feedback_items: Mapped[list[RecommendationFeedback]] = relationship(
        back_populates="user",
        foreign_keys="RecommendationFeedback.user_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class JournalEntry(Base):
    """Submitted text metadata and optional encrypted/raw text when storage is permitted."""

    __tablename__ = "journal_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    original_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_stored: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="text", nullable=False)
    consent_status: Mapped[str] = mapped_column(String(32), default="redacted", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="journal_entries")
    emotion_logs: Mapped[list[EmotionLog]] = relationship(
        back_populates="entry",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class EmotionLog(Base):
    """Persisted sentiment and emotion analysis results for a user."""

    __tablename__ = "emotion_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    entry_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("journal_entries.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    sentiment_label: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    sentiment_scores: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)
    predicted_emotions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    confidence_scores: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)
    intensity_estimate: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_low_confidence: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    model_name: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="emotion_logs")
    entry: Mapped[JournalEntry | None] = relationship(back_populates="emotion_logs")
    recommendations: Mapped[list[Recommendation]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (Index("ix_emotion_logs_user_created", "user_id", "created_at"),)


class Recommendation(Base):
    """Persisted optional well-being suggestion linked to an analysis."""

    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    analysis_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("emotion_logs.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    catalog_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    optional_action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="recommendations")
    analysis: Mapped[EmotionLog | None] = relationship(back_populates="recommendations")
    feedback_items: Mapped[list[RecommendationFeedback]] = relationship(
        back_populates="recommendation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RecommendationFeedback(Base):
    """User accept/reject feedback on a generated recommendation."""

    __tablename__ = "recommendation_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    recommendation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("recommendations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        server_default="pending",
        index=True,
        nullable=False,
    )
    admin_category: Mapped[str] = mapped_column(
        String(64),
        default="recommendation_quality",
        server_default="recommendation_quality",
        index=True,
        nullable=False,
    )
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="feedback_items", foreign_keys=[user_id])
    recommendation: Mapped[Recommendation] = relationship(back_populates="feedback_items")


class ManagedRecommendation(Base):
    """Admin-managed well-being recommendation catalog entry."""

    __tablename__ = "managed_recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    catalog_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    optional_action: Mapped[str] = mapped_column(Text, nullable=False)
    target_emotions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    target_sentiments: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    min_intensity: Mapped[str] = mapped_column(String(16), default="low", server_default="low", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), index=True, nullable=False)
    is_safety_critical: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )


class SupportTicket(Base):
    """User-submitted bug, model-accuracy, or general platform complaint/suggestion."""

    __tablename__ = "support_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending", index=True, nullable=False)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )


class AdminAuditLog(Base):
    """Immutable audit trail of security and administrative actions."""

    __tablename__ = "admin_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )


class SecurityEvent(Base):
    """Non-sensitive security and operational error telemetry for Admin monitoring."""

    __tablename__ = "security_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info", server_default="info", nullable=False)
    actor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detail: Mapped[str] = mapped_column(String(500), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        index=True,
        nullable=False,
    )

