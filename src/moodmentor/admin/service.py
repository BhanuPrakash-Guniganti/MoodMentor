"""Admin service layer for MoodMentor analytics, user management, recommendations, feedback, models, and audit logs."""

from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from moodmentor import __version__
from moodmentor.config import get_settings
from moodmentor.database.connection import check_database_health
from moodmentor.database.models import (
    AdminAuditLog,
    EmotionLog,
    ManagedRecommendation,
    Recommendation,
    RecommendationFeedback,
    SecurityEvent,
    SupportTicket,
    User,
)
from moodmentor.database.repositories import (
    AuditAndSecurityRepository,
    RecommendationRepository,
    UserRepository,
)
from moodmentor.emotion.model_loader import EKMAN_LABELS, resolve_model_source
from moodmentor.exceptions import (
    ConflictError,
    ModelUnavailableError,
    NotFoundError,
    ValidationError,
)
from moodmentor.recommendations.recommendation_catalog import RecommendationCategory

VALID_ACCOUNT_STATUSES = frozenset({"active", "inactive", "suspended"})
VALID_FEEDBACK_STATUSES = frozenset({"pending", "under_review", "resolved", "rejected"})
VALID_FEEDBACK_CATEGORIES = frozenset(
    {
        "incorrect_emotion_detection",
        "irrelevant_recommendation",
        "recommendation_quality",
        "application_bug",
        "file_upload_issue",
        "general_suggestion",
        "other",
    }
)
VALID_RECOMMENDATION_CATEGORIES: tuple[RecommendationCategory, ...] = (
    "breathing",
    "journaling",
    "mindfulness",
    "short_break",
    "gentle_activity",
    "reflective_writing",
    "positive_activity",
    "social_connection",
    "human_support",
    "general_check_in",
)
_CATALOG_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")


def _iso_day(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%d")


def _iso_week(dt: datetime) -> str:
    iso = dt.astimezone(UTC).isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _iso_month(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class AdminService:
    """Encapsulates all server-side Admin Panel operations with strict privacy and audit logging."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.user_repo = UserRepository(session)
        self.rec_repo = RecommendationRepository(session)
        self.audit_repo = AuditAndSecurityRepository(session)

    # ------------------------------------------------------------------
    # Dashboard & Anonymized Analytics
    # ------------------------------------------------------------------

    def get_dashboard_summary(
        self,
        *,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict[str, Any]:
        user_filters = []
        log_filters = []
        rec_filters = []
        fb_filters = []
        ticket_filters = []

        if start_date is not None:
            sd = _ensure_utc(start_date)
            user_filters.append(User.created_at >= sd)
            log_filters.append(EmotionLog.created_at >= sd)
            rec_filters.append(Recommendation.created_at >= sd)
            fb_filters.append(RecommendationFeedback.created_at >= sd)
            ticket_filters.append(SupportTicket.created_at >= sd)
        if end_date is not None:
            ed = _ensure_utc(end_date)
            user_filters.append(User.created_at <= ed)
            log_filters.append(EmotionLog.created_at <= ed)
            rec_filters.append(Recommendation.created_at <= ed)
            fb_filters.append(RecommendationFeedback.created_at <= ed)
            ticket_filters.append(SupportTicket.created_at <= ed)

        users = list(self.session.scalars(select(User).where(*user_filters)).all())
        logs = list(self.session.scalars(select(EmotionLog).where(*log_filters)).all())
        recs = list(self.session.scalars(select(Recommendation).where(*rec_filters)).all())
        fbs = list(self.session.scalars(select(RecommendationFeedback).where(*fb_filters)).all())
        tickets = list(self.session.scalars(select(SupportTicket).where(*ticket_filters)).all())

        # Include source_type counts from JournalEntry if linked
        entry_ids = [log.entry_id for log in logs if log.entry_id]
        source_counts: Counter[str] = Counter()
        if entry_ids:
            from moodmentor.database.models import JournalEntry

            entry_rows = self.session.execute(
                select(JournalEntry.source_type).where(JournalEntry.id.in_(entry_ids))
            ).all()
            for (stype,) in entry_rows:
                source_counts[str(stype)] += 1

        active_users = sum(1 for u in users if u.account_status == "active")
        inactive_or_suspended = sum(1 for u in users if u.account_status != "active")

        sentiment_counts: dict[str, int] = {"positive": 0, "neutral": 0, "negative": 0}
        ekman_counts: dict[str, int] = {lbl: 0 for lbl in EKMAN_LABELS}
        extra_emotion_counts: Counter[str] = Counter()
        daily_activity: Counter[str] = Counter()
        weekly_activity: Counter[str] = Counter()
        monthly_activity: Counter[str] = Counter()

        for log in logs:
            s_lbl = str(log.sentiment_label).lower()
            sentiment_counts[s_lbl] = sentiment_counts.get(s_lbl, 0) + 1
            for emo in log.predicted_emotions or []:
                lbl = str(emo.get("label", "")).lower()
                if lbl in ekman_counts:
                    ekman_counts[lbl] += 1
                elif lbl:
                    extra_emotion_counts[lbl] += 1
            daily_activity[_iso_day(log.created_at)] += 1
            weekly_activity[_iso_week(log.created_at)] += 1
            monthly_activity[_iso_month(log.created_at)] += 1

        reg_trend: Counter[str] = Counter()
        for u in users:
            reg_trend[_iso_day(u.created_at)] += 1

        rec_cat_counts: Counter[str] = Counter()
        for r in recs:
            rec_cat_counts[r.category] += 1

        fb_status_counts: Counter[str] = Counter()
        fb_rating_counts: Counter[str] = Counter()
        for fb in fbs:
            fb_status_counts[fb.admin_status] += 1
            fb_rating_counts[fb.status] += 1
        for t in tickets:
            fb_status_counts[t.status] += 1

        return {
            "total_users": len(users),
            "active_users": active_users,
            "inactive_or_suspended_users": inactive_or_suspended,
            "total_analyses": len(logs),
            "total_recommendations": len(recs),
            "total_feedback": len(fbs) + len(tickets),
            "sentiment_counts": sentiment_counts,
            "ekman_emotion_counts": ekman_counts,
            "extra_emotion_counts": dict(extra_emotion_counts),
            "registration_trend": [
                {"date": k, "count": v} for k, v in sorted(reg_trend.items())
            ],
            "daily_activity": [{"period": k, "count": v} for k, v in sorted(daily_activity.items())],
            "weekly_activity": [
                {"period": k, "count": v} for k, v in sorted(weekly_activity.items())
            ],
            "monthly_activity": [
                {"period": k, "count": v} for k, v in sorted(monthly_activity.items())
            ],
            "recommendation_category_counts": dict(rec_cat_counts),
            "feedback_status_counts": dict(fb_status_counts),
            "feedback_rating_counts": dict(fb_rating_counts),
            "source_type_counts": dict(source_counts),
        }

    def get_emotion_analytics(
        self,
        *,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        sentiment: str | None = None,
        emotion: str | None = None,
        model_name: str | None = None,
    ) -> dict[str, Any]:
        filters = []
        if start_date is not None:
            filters.append(EmotionLog.created_at >= _ensure_utc(start_date))
        if end_date is not None:
            filters.append(EmotionLog.created_at <= _ensure_utc(end_date))
        if sentiment:
            filters.append(EmotionLog.sentiment_label == sentiment.strip().lower())
        if model_name:
            filters.append(EmotionLog.model_name == model_name.strip().lower())

        logs = list(
            self.session.scalars(
                select(EmotionLog).where(*filters).order_by(EmotionLog.created_at.asc())
            ).all()
        )
        if emotion:
            target = emotion.strip().lower()
            logs = [
                row
                for row in logs
                if any(
                    str(e.get("label", "")).lower() == target
                    for e in (row.predicted_emotions or [])
                )
            ]

        total = len(logs)
        sentiment_counts: dict[str, int] = {"positive": 0, "neutral": 0, "negative": 0}
        ekman_counts: dict[str, int] = {lbl: 0 for lbl in EKMAN_LABELS}
        extra_emotion_counts: Counter[str] = Counter()
        model_counts: Counter[str] = Counter()
        daily_trends: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"period": "", "count": 0, "positive": 0, "neutral": 0, "negative": 0}
        )
        monthly_trends: Counter[str] = Counter()

        for log in logs:
            s_lbl = str(log.sentiment_label).lower()
            sentiment_counts[s_lbl] = sentiment_counts.get(s_lbl, 0) + 1
            model_counts[log.model_name] += 1

            for emo in log.predicted_emotions or []:
                lbl = str(emo.get("label", "")).lower()
                if lbl in ekman_counts:
                    ekman_counts[lbl] += 1
                elif lbl:
                    extra_emotion_counts[lbl] += 1

            day_key = _iso_day(log.created_at)
            daily_trends[day_key]["period"] = day_key
            daily_trends[day_key]["count"] += 1
            if s_lbl in daily_trends[day_key]:
                daily_trends[day_key][s_lbl] += 1
            monthly_trends[_iso_month(log.created_at)] += 1

        def _pct(count: int) -> float:
            return round((count / total) * 100.0, 2) if total > 0 else 0.0

        return {
            "total_analyses": total,
            "sentiment_counts": sentiment_counts,
            "sentiment_percentages": {
                "positive": _pct(sentiment_counts.get("positive", 0)),
                "neutral": _pct(sentiment_counts.get("neutral", 0)),
                "negative": _pct(sentiment_counts.get("negative", 0)),
            },
            "ekman_emotion_counts": ekman_counts,
            "extra_emotion_counts": dict(extra_emotion_counts),
            "model_usage_counts": dict(model_counts),
            "daily_trends": [daily_trends[k] for k in sorted(daily_trends.keys())],
            "monthly_trends": [{"period": k, "count": v} for k, v in sorted(monthly_trends.items())],
        }

    # ------------------------------------------------------------------
    # User Management
    # ------------------------------------------------------------------

    def list_users(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        role: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        filters = []
        if status:
            filters.append(User.account_status == status.strip().lower())
        if role:
            filters.append(User.role == role.strip().lower())
        if start_date is not None:
            filters.append(User.created_at >= _ensure_utc(start_date))
        if end_date is not None:
            filters.append(User.created_at <= _ensure_utc(end_date))

        users = list(
            self.session.scalars(
                select(User).where(*filters).order_by(User.created_at.desc())
            ).all()
        )
        if search:
            needle = search.strip().lower()
            users = [
                u for u in users if needle in u.email.lower() or needle in u.id.lower()
            ]

        total = len(users)
        page = users[offset : offset + limit]
        user_ids = [u.id for u in page]
        analysis_counts: dict[str, int] = {}
        if user_ids:
            rows = self.session.execute(
                select(EmotionLog.user_id, func.count(EmotionLog.id))
                .where(EmotionLog.user_id.in_(user_ids))
                .group_by(EmotionLog.user_id)
            ).all()
            analysis_counts = {str(uid): int(cnt) for uid, cnt in rows}

        items = [
            {
                "id": u.id,
                "email": u.email,
                "role": u.role,
                "account_status": u.account_status,
                "created_at": u.created_at,
                "consent_store_text": u.consent_store_text,
                "consent_analytics": u.consent_analytics,
                "analysis_count": analysis_counts.get(u.id, 0),
            }
            for u in page
        ]
        return items, total

    def get_user_detail(self, user_id: str) -> dict[str, Any]:
        user = self.user_repo.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")

        logs = list(
            self.session.scalars(
                select(EmotionLog).where(EmotionLog.user_id == user.id)
            ).all()
        )
        sentiment_counts: Counter[str] = Counter(log.sentiment_label for log in logs)
        rec_count = int(
            self.session.scalar(
                select(func.count(Recommendation.id)).where(Recommendation.user_id == user.id)
            )
            or 0
        )
        fb_count = int(
            self.session.scalar(
                select(func.count(RecommendationFeedback.id)).where(
                    RecommendationFeedback.user_id == user.id
                )
            )
            or 0
        )

        return {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "account_status": user.account_status,
            "created_at": user.created_at,
            "consent_store_text": user.consent_store_text,
            "consent_analytics": user.consent_analytics,
            "preferred_categories": list(user.preferred_categories or []),
            "analysis_count": len(logs),
            "recommendation_count": rec_count,
            "feedback_count": fb_count,
            "sentiment_counts": dict(sentiment_counts),
        }

    def update_user_status(
        self,
        *,
        admin_user: User,
        target_user_id: str,
        new_status: str,
    ) -> User:
        normalized = new_status.strip().lower()
        if normalized not in VALID_ACCOUNT_STATUSES:
            raise ValidationError(
                f"Invalid account status '{new_status}'. Choose active, inactive, or suspended."
            )
        target = self.user_repo.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("Target user not found.")

        if (
            target.role == "admin"
            and target.account_status == "active"
            and normalized != "active"
            and self.user_repo.count_active_admins() <= 1
        ):
            raise ConflictError("Cannot deactivate or suspend the last active administrator.")

        previous = target.account_status
        target.account_status = normalized
        self.session.commit()
        self.session.refresh(target)

        self.audit_repo.record_audit(
            actor_user_id=admin_user.id,
            actor_email=admin_user.email,
            action="user_status_updated",
            target_type="user",
            target_id=target.id,
            details={"previous_status": previous, "new_status": normalized},
        )
        return target

    def delete_user_by_admin(self, *, admin_user: User, target_user_id: str) -> None:
        target = self.user_repo.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("Target user not found.")
        if (
            target.role == "admin"
            and target.account_status == "active"
            and self.user_repo.count_active_admins() <= 1
        ):
            raise ConflictError("Cannot delete the last active administrator account.")
        target_id = target.id
        target_email = target.email
        self.user_repo.delete_user(target)
        self.audit_repo.record_audit(
            actor_user_id=admin_user.id,
            actor_email=admin_user.email,
            action="user_deleted",
            target_type="user",
            target_id=target_id,
            details={"deleted_email": target_email},
        )

    # ------------------------------------------------------------------
    # Recommendation Management
    # ------------------------------------------------------------------

    def list_managed_recommendations(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        is_active: bool | None = None,
    ) -> list[ManagedRecommendation]:
        self.rec_repo.seed_default_managed_recommendations()
        filters = []
        if category:
            filters.append(ManagedRecommendation.category == category.strip().lower())
        if is_active is not None:
            filters.append(ManagedRecommendation.is_active.is_(is_active))
        rows = list(
            self.session.scalars(
                select(ManagedRecommendation)
                .where(*filters)
                .order_by(ManagedRecommendation.created_at.asc())
            ).all()
        )
        if search:
            needle = search.strip().lower()
            rows = [
                r
                for r in rows
                if needle in r.title.lower()
                or needle in r.description.lower()
                or needle in r.catalog_id.lower()
            ]
        return rows

    def create_managed_recommendation(
        self,
        *,
        admin_user: User,
        catalog_id: str,
        title: str,
        description: str,
        category: str,
        optional_action: str,
        target_emotions: list[str],
        target_sentiments: list[str],
        min_intensity: str = "low",
        is_active: bool = True,
    ) -> ManagedRecommendation:
        self.rec_repo.seed_default_managed_recommendations()
        cid = catalog_id.strip().lower()
        if not _CATALOG_ID_RE.match(cid):
            raise ValidationError(
                "catalog_id must be 3-64 lowercase alphanumeric characters, '-' or '_'."
            )
        cat = category.strip().lower()
        if cat not in VALID_RECOMMENDATION_CATEGORIES:
            raise ValidationError(f"Unsupported recommendation category '{category}'.")
        if min_intensity not in {"low", "moderate", "high"}:
            raise ValidationError("min_intensity must be 'low', 'moderate', or 'high'.")
        if not title.strip() or not description.strip() or not optional_action.strip():
            raise ValidationError("Title, description, and optional_action cannot be empty.")

        existing = self.session.scalar(
            select(ManagedRecommendation).where(ManagedRecommendation.catalog_id == cid)
        )
        if existing is not None:
            raise ConflictError(f"Recommendation with catalog_id '{cid}' already exists.")

        clean_emotions = [e.strip().lower() for e in target_emotions if e.strip()]
        clean_sentiments = [
            s.strip().lower()
            for s in target_sentiments
            if s.strip().lower() in {"positive", "neutral", "negative"}
        ]
        if not clean_emotions:
            raise ValidationError("At least one target emotion is required.")
        if not clean_sentiments:
            raise ValidationError("At least one valid target sentiment is required.")

        rec = ManagedRecommendation(
            catalog_id=cid,
            title=title.strip(),
            description=description.strip(),
            category=cat,
            optional_action=optional_action.strip(),
            target_emotions=clean_emotions,
            target_sentiments=clean_sentiments,
            min_intensity=min_intensity,
            is_active=is_active,
            is_safety_critical=(cat == "human_support"),
        )
        self.session.add(rec)
        self.session.commit()
        self.session.refresh(rec)

        self.audit_repo.record_audit(
            actor_user_id=admin_user.id,
            actor_email=admin_user.email,
            action="recommendation_created",
            target_type="recommendation_catalog",
            target_id=rec.catalog_id,
            details={"category": rec.category, "title": rec.title},
        )
        return rec

    def update_managed_recommendation(
        self,
        *,
        admin_user: User,
        catalog_id: str,
        updates: dict[str, Any],
    ) -> ManagedRecommendation:
        self.rec_repo.seed_default_managed_recommendations()
        rec = self.session.scalar(
            select(ManagedRecommendation).where(
                ManagedRecommendation.catalog_id == catalog_id.strip().lower()
            )
        )
        if rec is None:
            raise NotFoundError("Managed recommendation not found.")

        if "is_active" in updates and updates["is_active"] is False and rec.is_safety_critical:
            raise ConflictError(
                "Safety-critical human-support recommendations cannot be deactivated."
            )

        if "category" in updates and updates["category"] is not None:
            cat = str(updates["category"]).strip().lower()
            if cat not in VALID_RECOMMENDATION_CATEGORIES:
                raise ValidationError(f"Unsupported recommendation category '{cat}'.")
            rec.category = cat

        for field in ("title", "description", "optional_action"):
            if field in updates and updates[field] is not None:
                val = str(updates[field]).strip()
                if not val:
                    raise ValidationError(f"{field} cannot be empty.")
                setattr(rec, field, val)

        if "target_emotions" in updates and updates["target_emotions"] is not None:
            emos = [str(e).strip().lower() for e in updates["target_emotions"] if str(e).strip()]
            if not emos:
                raise ValidationError("At least one target emotion is required.")
            rec.target_emotions = emos

        if "target_sentiments" in updates and updates["target_sentiments"] is not None:
            sents = [
                str(s).strip().lower()
                for s in updates["target_sentiments"]
                if str(s).strip().lower() in {"positive", "neutral", "negative"}
            ]
            if not sents:
                raise ValidationError("At least one valid target sentiment is required.")
            rec.target_sentiments = sents

        if "min_intensity" in updates and updates["min_intensity"] is not None:
            mi = str(updates["min_intensity"]).strip().lower()
            if mi not in {"low", "moderate", "high"}:
                raise ValidationError("min_intensity must be 'low', 'moderate', or 'high'.")
            rec.min_intensity = mi

        if "is_active" in updates and updates["is_active"] is not None:
            rec.is_active = bool(updates["is_active"])

        self.session.commit()
        self.session.refresh(rec)

        self.audit_repo.record_audit(
            actor_user_id=admin_user.id,
            actor_email=admin_user.email,
            action="recommendation_updated",
            target_type="recommendation_catalog",
            target_id=rec.catalog_id,
            details={"is_active": rec.is_active, "category": rec.category},
        )
        return rec

    def delete_managed_recommendation(self, *, admin_user: User, catalog_id: str) -> None:
        self.rec_repo.seed_default_managed_recommendations()
        rec = self.session.scalar(
            select(ManagedRecommendation).where(
                ManagedRecommendation.catalog_id == catalog_id.strip().lower()
            )
        )
        if rec is None:
            raise NotFoundError("Managed recommendation not found.")
        if rec.is_safety_critical:
            raise ConflictError("Safety-critical human-support recommendations cannot be deleted.")

        cid = rec.catalog_id
        self.session.delete(rec)
        self.session.commit()
        self.audit_repo.record_audit(
            actor_user_id=admin_user.id,
            actor_email=admin_user.email,
            action="recommendation_deleted",
            target_type="recommendation_catalog",
            target_id=cid,
            details={},
        )

    # ------------------------------------------------------------------
    # Feedback & Complaint Management
    # ------------------------------------------------------------------

    def create_support_ticket(
        self,
        *,
        user: User,
        category: str,
        subject: str,
        description: str,
    ) -> SupportTicket:
        cat = category.strip().lower()
        if cat not in VALID_FEEDBACK_CATEGORIES:
            raise ValidationError(f"Unsupported feedback category '{category}'.")
        if not subject.strip() or not description.strip():
            raise ValidationError("Subject and description cannot be empty.")

        ticket = SupportTicket(
            user_id=user.id,
            category=cat,
            subject=subject.strip(),
            description=description.strip(),
            status="pending",
        )
        self.session.add(ticket)
        self.session.commit()
        self.session.refresh(ticket)
        return ticket

    def list_admin_feedback(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        status: str | None = None,
        feedback_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        unified: list[dict[str, Any]] = []

        if feedback_type in (None, "", "recommendation_rating"):
            stmt = select(RecommendationFeedback, Recommendation).join(
                Recommendation,
                RecommendationFeedback.recommendation_id == Recommendation.id,
            )
            for fb, rec in self.session.execute(stmt).all():
                unified.append(
                    {
                        "id": fb.id,
                        "feedback_type": "recommendation_rating",
                        "user_id": fb.user_id,
                        "recommendation_id": fb.recommendation_id,
                        "catalog_id": rec.catalog_id,
                        "category": fb.admin_category,
                        "rating": fb.status,
                        "subject": rec.title,
                        "comment": fb.comment,
                        "status": fb.admin_status,
                        "admin_note": fb.admin_note,
                        "reviewed_by_id": fb.reviewed_by_id,
                        "reviewed_at": fb.reviewed_at,
                        "created_at": fb.created_at,
                    }
                )

        if feedback_type in (None, "", "support_ticket"):
            for t in self.session.scalars(select(SupportTicket)).all():
                unified.append(
                    {
                        "id": t.id,
                        "feedback_type": "support_ticket",
                        "user_id": t.user_id,
                        "recommendation_id": None,
                        "catalog_id": None,
                        "category": t.category,
                        "rating": None,
                        "subject": t.subject,
                        "comment": t.description,
                        "status": t.status,
                        "admin_note": t.admin_note,
                        "reviewed_by_id": t.reviewed_by_id,
                        "reviewed_at": t.reviewed_at,
                        "created_at": t.created_at,
                    }
                )

        if category:
            cat = category.strip().lower()
            unified = [item for item in unified if item["category"] == cat]
        if status:
            st = status.strip().lower()
            unified = [item for item in unified if item["status"] == st]
        if search:
            needle = search.strip().lower()
            unified = [
                item
                for item in unified
                if needle in (item["subject"] or "").lower()
                or needle in (item["comment"] or "").lower()
                or needle in (item["recommendation_id"] or "").lower()
                or needle in item["id"].lower()
            ]

        unified.sort(key=lambda item: item["created_at"], reverse=True)
        total = len(unified)
        return unified[offset : offset + limit], total

    def update_feedback_status(
        self,
        *,
        admin_user: User,
        feedback_id: str,
        status: str,
        category: str | None = None,
        admin_note: str | None = None,
    ) -> dict[str, Any]:
        norm_status = status.strip().lower()
        if norm_status not in VALID_FEEDBACK_STATUSES:
            raise ValidationError(
                f"Invalid status '{status}'. Must be one of {sorted(VALID_FEEDBACK_STATUSES)}."
            )
        if category is not None and category.strip().lower() not in VALID_FEEDBACK_CATEGORIES:
            raise ValidationError(f"Unsupported category '{category}'.")

        now = datetime.now(UTC)
        fb = self.session.get(RecommendationFeedback, feedback_id)
        if fb is not None:
            prev_status = fb.admin_status
            fb.admin_status = norm_status
            if category is not None:
                fb.admin_category = category.strip().lower()
            if admin_note is not None:
                fb.admin_note = admin_note.strip()
            fb.reviewed_by_id = admin_user.id
            fb.reviewed_at = now
            self.session.commit()
            self.session.refresh(fb)
            self.audit_repo.record_audit(
                actor_user_id=admin_user.id,
                actor_email=admin_user.email,
                action="feedback_status_updated",
                target_type="recommendation_feedback",
                target_id=fb.id,
                details={"previous_status": prev_status, "new_status": norm_status},
            )
            return {
                "id": fb.id,
                "feedback_type": "recommendation_rating",
                "status": fb.admin_status,
                "category": fb.admin_category,
                "admin_note": fb.admin_note,
                "reviewed_at": fb.reviewed_at,
            }

        ticket = self.session.get(SupportTicket, feedback_id)
        if ticket is not None:
            prev_status = ticket.status
            ticket.status = norm_status
            if category is not None:
                ticket.category = category.strip().lower()
            if admin_note is not None:
                ticket.admin_note = admin_note.strip()
            ticket.reviewed_by_id = admin_user.id
            ticket.reviewed_at = now
            self.session.commit()
            self.session.refresh(ticket)
            self.audit_repo.record_audit(
                actor_user_id=admin_user.id,
                actor_email=admin_user.email,
                action="feedback_status_updated",
                target_type="support_ticket",
                target_id=ticket.id,
                details={"previous_status": prev_status, "new_status": norm_status},
            )
            return {
                "id": ticket.id,
                "feedback_type": "support_ticket",
                "status": ticket.status,
                "category": ticket.category,
                "admin_note": ticket.admin_note,
                "reviewed_at": ticket.reviewed_at,
            }

        raise NotFoundError("Feedback record not found.")

    # ------------------------------------------------------------------
    # AI Model Monitoring (Read-Only)
    # ------------------------------------------------------------------

    def get_model_monitoring(self) -> dict[str, Any]:
        settings = get_settings()
        model_dir = Path(settings.model_path)

        # Runtime availability probes (never downloads or mutates weights)
        vader_ok = True
        try:
            from moodmentor.sentiment.vader_analyzer import get_vader_analyzer

            get_vader_analyzer()
        except Exception:
            vader_ok = False

        spacy_ok = True
        try:
            from moodmentor.preprocessing.lemmatizer import load_spacy_model

            load_spacy_model(settings.spacy_model)
        except Exception:
            spacy_ok = False

        def _check_hf_or_local(family: str) -> tuple[str, str, bool]:
            try:
                source, version = resolve_model_source(family)  # type: ignore[arg-type]
            except ModelUnavailableError:
                return f"unavailable ({family})", "unavailable", False
            p = Path(source)
            if p.exists():
                return source, version, True
            cache_dir = (
                Path.home()
                / ".cache"
                / "huggingface"
                / "hub"
                / f"models--{source.replace('/', '--')}"
            )
            return source, version, cache_dir.exists()

        distil_src, distil_ver, distil_avail = _check_hf_or_local("distilbert")
        bert_src, bert_ver, bert_avail = _check_hf_or_local("bert")

        models_summary = [
            {
                "name": "DistilBERT",
                "family": "distilbert",
                "model_id": distil_src,
                "version": distil_ver,
                "model_type": "Transformer (Emotion Classifier)",
                "available": distil_avail,
                "is_default": settings.model_name == "distilbert",
            },
            {
                "name": "BERT",
                "family": "bert",
                "model_id": bert_src,
                "version": bert_ver,
                "model_type": "Transformer (Emotion Classifier)",
                "available": bert_avail,
                "is_default": settings.model_name == "bert",
            },
            {
                "name": "NLTK VADER",
                "family": "vader",
                "model_id": "nltk.sentiment.vader",
                "version": "lexicon",
                "model_type": "Rule/Lexicon Sentiment Analyzer",
                "available": vader_ok,
                "is_default": True,
            },
            {
                "name": "spaCy Lemmatizer",
                "family": "spacy",
                "model_id": settings.spacy_model,
                "version": "installed" if spacy_ok else "missing",
                "model_type": "NLP Preprocessing",
                "available": spacy_ok,
                "is_default": True,
            },
        ]

        evaluations = self.get_model_evaluations(model_dir)
        return {
            "models": models_summary,
            "evaluations": evaluations,
        }

    def get_model_evaluations(self, model_dir: Path | None = None) -> dict[str, Any]:
        base = model_dir or Path(get_settings().model_path)
        reports: list[dict[str, Any]] = []

        def _load_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
            if not path.exists():
                return None, None
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()
                return json.loads(path.read_text(encoding="utf-8")), mtime
            except Exception:
                return None, None

        baseline_data, baseline_date = _load_json(base / "evaluation_report.json")
        v2_data, v2_date = _load_json(base / "evaluation_report_v2.json")
        v2_meta, v2_meta_date = _load_json(base / "distilbert-goemotions-v2" / "model_metadata.json")
        pilot_meta, pilot_date = _load_json(base / "distilbert-goemotions-pilot" / "model_metadata.json")

        if baseline_data:
            for family in ("distilbert", "bert"):
                goe = (baseline_data.get("goemotions") or {}).get(family)
                if goe:
                    reports.append(
                        {
                            "report_name": "Baseline GoEmotions Test (evaluation_report.json)",
                            "model_name": family,
                            "model_id": goe.get("model_id"),
                            "split_type": "test",
                            "dataset": "GoEmotions (overlapping labels)",
                            "accuracy": goe.get("exact_match_accuracy"),
                            "precision": goe.get("macro_precision"),
                            "recall": goe.get("macro_recall"),
                            "macro_f1": goe.get("macro_f1"),
                            "micro_f1": goe.get("micro_f1"),
                            "latency_ms": goe.get("latency_ms_per_entry"),
                            "evaluation_date": baseline_date,
                        }
                    )
                isear = (baseline_data.get("isear") or {}).get(family)
                if isear and isear.get("status") == "evaluated":
                    macro_avg = (isear.get("classification_report") or {}).get("macro avg") or {}
                    reports.append(
                        {
                            "report_name": "Baseline ISEAR Held-Out (evaluation_report.json)",
                            "model_name": family,
                            "model_id": (goe or {}).get("model_id"),
                            "split_type": "test",
                            "dataset": "ISEAR (held-out)",
                            "accuracy": isear.get("accuracy"),
                            "precision": round(float(macro_avg["precision"]), 4)
                            if "precision" in macro_avg
                            else None,
                            "recall": round(float(macro_avg["recall"]), 4)
                            if "recall" in macro_avg
                            else None,
                            "macro_f1": isear.get("macro_f1"),
                            "micro_f1": None,
                            "latency_ms": None,
                            "evaluation_date": baseline_date,
                        }
                    )

            semeval = baseline_data.get("semeval_binary") or {}
            if semeval.get("status") == "evaluated":
                reports.append(
                    {
                        "report_name": "Baseline SemEval Polarity (evaluation_report.json)",
                        "model_name": "vader",
                        "model_id": "nltk.sentiment.vader",
                        "split_type": "test",
                        "dataset": "SemEval-2018 Binary",
                        "accuracy": semeval.get("vader_polarity_accuracy"),
                        "precision": None,
                        "recall": None,
                        "macro_f1": semeval.get("vader_macro_f1"),
                        "micro_f1": None,
                        "latency_ms": None,
                        "evaluation_date": baseline_date,
                    }
                )
                for family, mdata in (semeval.get("models") or {}).items():
                    reports.append(
                        {
                            "report_name": "Baseline SemEval Polarity (evaluation_report.json)",
                            "model_name": family,
                            "model_id": None,
                            "split_type": "test",
                            "dataset": "SemEval-2018 Binary",
                            "accuracy": mdata.get("polarity_accuracy"),
                            "precision": None,
                            "recall": None,
                            "macro_f1": mdata.get("macro_f1"),
                            "micro_f1": None,
                            "latency_ms": round(
                                (float(mdata["elapsed_seconds"]) / max(int(semeval.get("num_samples", 500)), 1))
                                * 1000.0,
                                2,
                            )
                            if "elapsed_seconds" in mdata
                            else None,
                            "evaluation_date": baseline_date,
                        }
                    )

        if v2_meta:
            val_m = v2_meta.get("validation_metrics") or {}
            reports.append(
                {
                    "report_name": "DistilBERT GoEmotions v2 Validation (model_metadata.json)",
                    "model_name": "distilbert",
                    "model_id": "models/distilbert-goemotions-v2",
                    "split_type": "validation",
                    "dataset": f"GoEmotions Ekman 7-class (n={v2_meta.get('val_samples')})",
                    "accuracy": val_m.get("eval_exact_match_accuracy"),
                    "precision": val_m.get("eval_macro_precision"),
                    "recall": val_m.get("eval_macro_recall"),
                    "macro_f1": val_m.get("eval_macro_f1"),
                    "micro_f1": val_m.get("eval_micro_f1"),
                    "latency_ms": round(
                        (float(val_m["eval_runtime"]) / max(int(v2_meta.get("val_samples", 500)), 1))
                        * 1000.0,
                        2,
                    )
                    if "eval_runtime" in val_m
                    else None,
                    "evaluation_date": v2_meta_date,
                }
            )

        if v2_data:
            goe_v2 = (v2_data.get("goemotions") or {}).get("distilbert")
            if goe_v2:
                reports.append(
                    {
                        "report_name": "DistilBERT GoEmotions v2 Test (evaluation_report_v2.json)",
                        "model_name": "distilbert",
                        "model_id": goe_v2.get("model_id"),
                        "split_type": "test",
                        "dataset": "GoEmotions Ekman 7-class",
                        "accuracy": goe_v2.get("exact_match_accuracy"),
                        "precision": goe_v2.get("macro_precision"),
                        "recall": goe_v2.get("macro_recall"),
                        "macro_f1": goe_v2.get("macro_f1"),
                        "micro_f1": goe_v2.get("micro_f1"),
                        "latency_ms": goe_v2.get("latency_ms_per_entry"),
                        "evaluation_date": v2_date,
                    }
                )

        if pilot_meta:
            val_p = pilot_meta.get("validation_metrics") or {}
            reports.append(
                {
                    "report_name": "DistilBERT Pilot v1 Validation (model_metadata.json)",
                    "model_name": "distilbert",
                    "model_id": "models/distilbert-goemotions-pilot",
                    "split_type": "validation",
                    "dataset": f"GoEmotions Ekman 7-class (n={pilot_meta.get('val_samples')})",
                    "accuracy": val_p.get("eval_exact_match_accuracy"),
                    "precision": val_p.get("eval_macro_precision"),
                    "recall": val_p.get("eval_macro_recall"),
                    "macro_f1": val_p.get("eval_macro_f1"),
                    "micro_f1": val_p.get("eval_micro_f1"),
                    "latency_ms": None,
                    "evaluation_date": pilot_date,
                }
            )

        return {
            "records": reports,
            "baseline_report_present": baseline_data is not None,
            "v2_report_present": v2_data is not None,
            "raw_baseline": baseline_data,
            "raw_v2": v2_data,
        }

    # ------------------------------------------------------------------
    # Security & System Monitoring
    # ------------------------------------------------------------------

    def get_system_health(self) -> dict[str, Any]:
        settings = get_settings()
        db_ok = check_database_health()
        failed_logins = int(
            self.session.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.event_type == "failed_login"
                )
            )
            or 0
        )
        file_errors = int(
            self.session.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.event_type == "file_upload_error"
                )
            )
            or 0
        )
        audit_count = int(
            self.session.scalar(select(func.count(AdminAuditLog.id))) or 0
        )
        monitoring = self.get_model_monitoring()
        return {
            "status": "ok" if db_ok else "degraded",
            "app_name": settings.app_name,
            "app_env": settings.app_env,
            "version": __version__,
            "database_connected": db_ok,
            "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
            "default_model": settings.model_name,
            "failed_login_count": failed_logins,
            "file_processing_error_count": file_errors,
            "audit_log_count": audit_count,
            "pid": os.getpid(),
            "models": monitoring["models"],
        }

    def list_audit_logs(
        self,
        *,
        action: str | None = None,
        target_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[AdminAuditLog], int]:
        filters = []
        if action:
            filters.append(AdminAuditLog.action == action.strip().lower())
        if target_type:
            filters.append(AdminAuditLog.target_type == target_type.strip().lower())
        all_rows = list(
            self.session.scalars(
                select(AdminAuditLog).where(*filters).order_by(AdminAuditLog.created_at.desc())
            ).all()
        )
        return all_rows[offset : offset + limit], len(all_rows)

    def list_security_events(
        self,
        *,
        event_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[SecurityEvent], int]:
        filters = []
        if event_type:
            filters.append(SecurityEvent.event_type == event_type.strip().lower())
        all_rows = list(
            self.session.scalars(
                select(SecurityEvent).where(*filters).order_by(SecurityEvent.created_at.desc())
            ).all()
        )
        return all_rows[offset : offset + limit], len(all_rows)
