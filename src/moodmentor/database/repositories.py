"""Repository data-access layer enforcing user isolation and consent rules."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from moodmentor.database.models import (
    AdminAuditLog,
    EmotionLog,
    JournalEntry,
    ManagedRecommendation,
    Recommendation,
    RecommendationFeedback,
    SecurityEvent,
    User,
)
from moodmentor.recommendations.recommendation_catalog import RECOMMENDATION_CATALOG, CatalogItem


class UserRepository:
    """Data access helpers for User accounts and privacy preferences."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: str) -> User | None:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        password_hash: str,
        consent_store_text: bool = False,
        consent_analytics: bool = True,
        preferred_categories: list[str] | None = None,
        role: str = "user",
    ) -> User:
        if role not in {"user", "admin"}:
            raise ValueError(f"Unsupported role '{role}'.")
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            consent_store_text=consent_store_text,
            consent_analytics=consent_analytics,
            preferred_categories=preferred_categories or [],
            role=role,
        )
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    def count_active_admins(self) -> int:
        stmt = select(func.count(User.id)).where(
            User.role == "admin",
            User.account_status == "active",
        )
        return int(self.session.scalar(stmt) or 0)

    def update_password_hash(self, user: User, password_hash: str) -> User:
        user.password_hash = password_hash
        user.token_version = int(user.token_version or 0) + 1
        self.session.commit()
        self.session.refresh(user)
        return user

    def update_preferences(
        self,
        user: User,
        *,
        consent_store_text: bool | None = None,
        consent_analytics: bool | None = None,
        preferred_categories: list[str] | None = None,
    ) -> User:
        if consent_store_text is not None:
            user.consent_store_text = consent_store_text
        if consent_analytics is not None:
            user.consent_analytics = consent_analytics
        if preferred_categories is not None:
            user.preferred_categories = preferred_categories
        self.session.commit()
        self.session.refresh(user)
        return user

    def delete_user(self, user: User) -> None:
        self.session.delete(user)
        self.session.commit()


class AnalysisRepository:
    """Data access helpers for JournalEntry and EmotionLog records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_analysis(
        self,
        *,
        user_id: str,
        original_text: str | None,
        store_text: bool,
        source_type: str,
        sentiment_label: str,
        sentiment_scores: dict[str, float],
        predicted_emotions: list[dict[str, Any]],
        confidence_scores: dict[str, float],
        intensity_estimate: dict[str, Any] | None,
        is_low_confidence: bool,
        model_name: str,
        model_version: str,
    ) -> EmotionLog:
        entry = JournalEntry(
            user_id=user_id,
            original_text=original_text if store_text else None,
            text_stored=store_text,
            source_type=source_type,
            consent_status="stored" if store_text else "redacted",
        )
        self.session.add(entry)
        self.session.flush()

        log = EmotionLog(
            user_id=user_id,
            entry_id=entry.id,
            sentiment_label=sentiment_label,
            sentiment_scores=sentiment_scores,
            predicted_emotions=predicted_emotions,
            confidence_scores=confidence_scores,
            intensity_estimate=intensity_estimate,
            is_low_confidence=is_low_confidence,
            model_name=model_name,
            model_version=model_version,
        )
        self.session.add(log)
        self.session.commit()
        self.session.refresh(log)
        return log

    def get_user_analysis(self, user_id: str, analysis_id: str) -> EmotionLog | None:
        stmt = (
            select(EmotionLog)
            .options(joinedload(EmotionLog.entry))
            .where(EmotionLog.id == analysis_id, EmotionLog.user_id == user_id)
        )
        return self.session.scalar(stmt)

    def list_user_history(
        self,
        user_id: str,
        *,
        limit: int = 20,
        offset: int = 0,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        sentiment: str | None = None,
        emotion: str | None = None,
        search_query: str | None = None,
    ) -> tuple[list[EmotionLog], int]:
        filters = [EmotionLog.user_id == user_id]
        if start_date is not None:
            filters.append(EmotionLog.created_at >= start_date)
        if end_date is not None:
            filters.append(EmotionLog.created_at <= end_date)
        if sentiment:
            filters.append(EmotionLog.sentiment_label == sentiment.lower())

        if not emotion and not search_query:
            total = int(
                self.session.scalar(select(func.count(EmotionLog.id)).where(*filters)) or 0
            )
            paginated = list(
                self.session.scalars(
                    select(EmotionLog)
                    .options(joinedload(EmotionLog.entry))
                    .where(*filters)
                    .order_by(EmotionLog.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
                .unique()
                .all()
            )
            return paginated, total

        stmt = (
            select(EmotionLog)
            .options(joinedload(EmotionLog.entry))
            .where(*filters)
            .order_by(EmotionLog.created_at.desc())
        )
        all_rows = list(self.session.scalars(stmt).unique().all())

        # Filter in Python cleanly for JSON emotion lists and optional stored-text search
        if emotion:
            target = emotion.strip().lower()
            all_rows = [
                row
                for row in all_rows
                if any(
                    str(item.get("label", "")).lower() == target
                    for item in (row.predicted_emotions or [])
                )
            ]
        if search_query:
            needle = search_query.strip().lower()
            all_rows = [
                row
                for row in all_rows
                if (row.entry and row.entry.original_text and needle in row.entry.original_text.lower())
                or needle in row.sentiment_label.lower()
                or any(needle in str(e.get("label", "")).lower() for e in (row.predicted_emotions or []))
            ]

        total = len(all_rows)
        paginated = all_rows[offset : offset + limit]
        return paginated, total

    def delete_user_analysis(self, user_id: str, analysis_id: str) -> bool:
        log = self.get_user_analysis(user_id, analysis_id)
        if log is None:
            return False
        entry = log.entry
        self.session.delete(log)
        self.session.flush()
        if entry is not None:
            self.session.delete(entry)
        self.session.commit()
        return True


class RecommendationRepository:
    """Data access helpers for Recommendation and RecommendationFeedback records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def save_recommendations(
        self,
        *,
        user_id: str,
        analysis_id: str | None,
        items: list[dict[str, Any]],
    ) -> list[Recommendation]:
        created: list[Recommendation] = []
        for item in items:
            rec = Recommendation(
                id=item["recommendation_id"],
                user_id=user_id,
                analysis_id=analysis_id,
                catalog_id=item["catalog_id"],
                title=item["title"],
                description=item["description"],
                category=item["category"],
                reason=item["reason"],
                optional_action=item["optional_action"],
            )
            self.session.add(rec)
            created.append(rec)
        self.session.commit()
        for rec in created:
            self.session.refresh(rec)
        return created

    def get_user_recommendation(self, user_id: str, recommendation_id: str) -> Recommendation | None:
        stmt = select(Recommendation).where(
            Recommendation.id == recommendation_id,
            Recommendation.user_id == user_id,
        )
        return self.session.scalar(stmt)

    def list_user_recommendations(self, user_id: str, limit: int = 50) -> list[Recommendation]:
        stmt = (
            select(Recommendation)
            .options(joinedload(Recommendation.feedback_items))
            .where(Recommendation.user_id == user_id)
            .order_by(Recommendation.created_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt).unique().all())

    def record_feedback(
        self,
        *,
        user_id: str,
        recommendation_id: str,
        status: str,
        comment: str | None = None,
    ) -> RecommendationFeedback:
        existing = self.session.scalar(
            select(RecommendationFeedback).where(
                RecommendationFeedback.user_id == user_id,
                RecommendationFeedback.recommendation_id == recommendation_id,
            )
        )
        if existing is not None:
            existing.status = status
            existing.comment = comment
            self.session.commit()
            self.session.refresh(existing)
            return existing

        fb = RecommendationFeedback(
            user_id=user_id,
            recommendation_id=recommendation_id,
            status=status,
            comment=comment,
        )
        self.session.add(fb)
        self.session.commit()
        self.session.refresh(fb)
        return fb

    def get_feedback_weights(self, user_id: str) -> dict[str, int]:
        stmt = (
            select(Recommendation.category, RecommendationFeedback.status)
            .join(RecommendationFeedback, RecommendationFeedback.recommendation_id == Recommendation.id)
            .where(RecommendationFeedback.user_id == user_id)
        )
        weights: dict[str, int] = {}
        for category, status in self.session.execute(stmt).all():
            delta = 1 if status == "accepted" else -1
            weights[category] = weights.get(category, 0) + delta
        return weights

    def get_feedback_summary(self, user_id: str) -> dict[str, Any]:
        accepted = self.session.scalar(
            select(func.count(RecommendationFeedback.id)).where(
                RecommendationFeedback.user_id == user_id,
                RecommendationFeedback.status == "accepted",
            )
        ) or 0
        rejected = self.session.scalar(
            select(func.count(RecommendationFeedback.id)).where(
                RecommendationFeedback.user_id == user_id,
                RecommendationFeedback.status == "rejected",
            )
        ) or 0
        total = accepted + rejected
        acceptance_rate = round((accepted / total) * 100.0, 2) if total > 0 else 0.0
        return {
            "accepted": int(accepted),
            "rejected": int(rejected),
            "total": int(total),
            "acceptance_rate_pct": acceptance_rate,
        }

    def seed_default_managed_recommendations(self) -> int:
        """Seed managed_recommendations idempotently from the built-in catalog if empty."""
        existing_count = int(
            self.session.scalar(select(func.count(ManagedRecommendation.id))) or 0
        )
        if existing_count > 0:
            return 0
        inserted = 0
        for item in RECOMMENDATION_CATALOG:
            rec = ManagedRecommendation(
                catalog_id=item.catalog_id,
                title=item.title,
                description=item.description,
                category=item.category,
                optional_action=item.optional_action,
                target_emotions=list(item.target_emotions),
                target_sentiments=list(item.target_sentiments),
                min_intensity=item.min_intensity,
                is_active=True,
                is_safety_critical=(item.category == "human_support"),
            )
            self.session.add(rec)
            inserted += 1
        self.session.commit()
        return inserted

    def get_active_catalog_items(self) -> tuple[CatalogItem, ...]:
        """Return active DB-managed recommendations as CatalogItem objects for the engine."""
        self.seed_default_managed_recommendations()
        stmt = (
            select(ManagedRecommendation)
            .where(ManagedRecommendation.is_active.is_(True))
            .order_by(ManagedRecommendation.created_at.asc())
        )
        rows = list(self.session.scalars(stmt).all())
        return tuple(
            CatalogItem(
                catalog_id=row.catalog_id,
                title=row.title,
                description=row.description,
                category=row.category,  # type: ignore[arg-type]
                optional_action=row.optional_action,
                target_emotions=tuple(row.target_emotions or []),
                target_sentiments=tuple(row.target_sentiments or []),
                min_intensity=row.min_intensity,
            )
            for row in rows
        )


class AuditAndSecurityRepository:
    """Append-only persistence for administrative audit logs and non-sensitive security events."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def record_audit(
        self,
        *,
        actor_user_id: str | None,
        actor_email: str,
        action: str,
        target_type: str,
        target_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AdminAuditLog:
        log = AdminAuditLog(
            actor_user_id=actor_user_id,
            actor_email=actor_email.strip().lower(),
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )
        self.session.add(log)
        self.session.commit()
        self.session.refresh(log)
        return log

    def record_security_event(
        self,
        *,
        event_type: str,
        detail: str,
        severity: str = "info",
        actor_email: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SecurityEvent:
        evt = SecurityEvent(
            event_type=event_type,
            severity=severity,
            actor_email=actor_email.strip().lower() if actor_email else None,
            detail=detail[:500],
            metadata_json=metadata or {},
        )
        self.session.add(evt)
        self.session.commit()
        self.session.refresh(evt)
        return evt

