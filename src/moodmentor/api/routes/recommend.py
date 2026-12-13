"""Personalized well-being recommendation and feedback routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from moodmentor.api.admin_schemas import CreateSupportTicketRequest, SupportTicketResponse
from moodmentor.api.dependencies import enforce_rate_limit, get_current_user
from moodmentor.api.schemas import (
    FeedbackRequest,
    FeedbackResponse,
    FeedbackSummaryResponse,
    RecommendationCard,
    RecommendRequest,
    RecommendResponse,
)
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import SupportTicket, User
from moodmentor.database.repositories import AnalysisRepository, RecommendationRepository
from moodmentor.exceptions import NotFoundError, ValidationError
from moodmentor.recommendations.recommendation_engine import (
    RECOMMENDATION_DISCLAIMER,
    RecommendationInput,
    generate_recommendations,
)

router = APIRouter(tags=["Recommendations"])


@router.post(
    "/recommend",
    response_model=RecommendResponse,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Generate optional well-being recommendations from an analysis or emotion profile",
)
def recommend(
    payload: RecommendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> RecommendResponse:
    analysis_repo = AnalysisRepository(db)
    rec_repo = RecommendationRepository(db)

    emotions_map = payload.emotions or {}
    sentiment_label = payload.sentiment_label
    intensity_level = payload.intensity_level
    is_low_confidence = payload.is_low_confidence
    safety_text: str | None = None

    if payload.analysis_id:
        log = analysis_repo.get_user_analysis(current_user.id, payload.analysis_id)
        if log is None:
            raise NotFoundError("Analysis record not found for this account.")
        emotions_map = dict(log.confidence_scores or {})
        sentiment_label = log.sentiment_label  # type: ignore[assignment]
        intensity_level = str((log.intensity_estimate or {}).get("level", "undetermined"))  # type: ignore[assignment]
        is_low_confidence = log.is_low_confidence
        if log.entry and log.entry.original_text:
            safety_text = log.entry.original_text
    elif not emotions_map:
        raise ValidationError("Provide either 'analysis_id' or a non-empty 'emotions' score map.")

    feedback_weights = rec_repo.get_feedback_weights(current_user.id)
    engine_input = RecommendationInput(
        analysis_id=payload.analysis_id,
        emotions=emotions_map,
        sentiment_label=sentiment_label,
        intensity_level=intensity_level,
        is_low_confidence=is_low_confidence,
        preferred_categories=list(current_user.preferred_categories or []),
        feedback_history=feedback_weights,
        source_text_for_safety_check=safety_text,
        max_recommendations=payload.max_recommendations,
    )

    active_catalog = rec_repo.get_active_catalog_items()
    generated = generate_recommendations(engine_input, catalog_items=active_catalog)
    saved_records = rec_repo.save_recommendations(
        user_id=current_user.id,
        analysis_id=payload.analysis_id,
        items=[item.model_dump() for item in generated],
    )

    cards = [
        RecommendationCard(
            recommendation_id=rec.id,
            analysis_id=rec.analysis_id,
            catalog_id=rec.catalog_id,
            title=rec.title,
            description=rec.description,
            category=rec.category,
            reason=rec.reason,
            optional_action=rec.optional_action,
            feedback_status="pending",
            disclaimer=RECOMMENDATION_DISCLAIMER,
            created_at=rec.created_at,
        )
        for rec in saved_records
    ]
    return RecommendResponse(recommendations=cards)


@router.get(
    "/recommend",
    response_model=RecommendResponse,
    summary="List previously generated recommendations for the current user",
)
def list_recommendations(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> RecommendResponse:
    records = RecommendationRepository(db).list_user_recommendations(current_user.id, limit=limit)
    cards = []
    for rec in records:
        fb_status = rec.feedback_items[0].status if rec.feedback_items else "pending"
        cards.append(
            RecommendationCard(
                recommendation_id=rec.id,
                analysis_id=rec.analysis_id,
                catalog_id=rec.catalog_id,
                title=rec.title,
                description=rec.description,
                category=rec.category,
                reason=rec.reason,
                optional_action=rec.optional_action,
                feedback_status=fb_status,  # type: ignore[arg-type]
                disclaimer=RECOMMENDATION_DISCLAIMER,
                created_at=rec.created_at,
            )
        )
    return RecommendResponse(recommendations=cards)


@router.get(
    "/recommend/summary",
    response_model=FeedbackSummaryResponse,
    summary="Get recommendation acceptance and rejection statistics",
)
def feedback_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> FeedbackSummaryResponse:
    summary = RecommendationRepository(db).get_feedback_summary(current_user.id)
    return FeedbackSummaryResponse(**summary)


@router.post(
    "/recommend/{recommendation_id}/feedback",
    response_model=FeedbackResponse,
    summary="Submit accept or reject feedback for a recommendation",
)
def submit_feedback(
    recommendation_id: str,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> FeedbackResponse:
    repo = RecommendationRepository(db)
    rec = repo.get_user_recommendation(current_user.id, recommendation_id)
    if rec is None:
        raise NotFoundError("Recommendation not found for this account.")

    fb = repo.record_feedback(
        user_id=current_user.id,
        recommendation_id=recommendation_id,
        status=payload.status,
        comment=payload.comment,
    )
    return FeedbackResponse(
        feedback_id=fb.id,
        recommendation_id=fb.recommendation_id,
        status=fb.status,  # type: ignore[arg-type]
        comment=fb.comment,
        created_at=fb.created_at,
    )


@router.post(
    "/feedback",
    response_model=SupportTicketResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Submit general platform, emotion accuracy, or bug feedback",
)
def submit_support_ticket(
    payload: CreateSupportTicketRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> SupportTicketResponse:
    from moodmentor.admin.service import AdminService

    ticket = AdminService(db).create_support_ticket(
        user=current_user,
        category=payload.category,
        subject=payload.subject,
        description=payload.description,
    )
    return SupportTicketResponse(
        id=ticket.id,
        category=ticket.category,
        subject=ticket.subject,
        description=ticket.description,
        status=ticket.status,
        admin_note=ticket.admin_note,
        created_at=ticket.created_at,
    )


@router.get(
    "/feedback",
    response_model=list[SupportTicketResponse],
    summary="List the authenticated user's submitted support feedback",
)
def list_user_support_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> list[SupportTicketResponse]:
    rows = list(
        db.scalars(
            select(SupportTicket)
            .where(SupportTicket.user_id == current_user.id)
            .order_by(SupportTicket.created_at.desc())
        ).all()
    )
    return [
        SupportTicketResponse(
            id=r.id,
            category=r.category,
            subject=r.subject,
            description=r.description,
            status=r.status,
            admin_note=r.admin_note,
            created_at=r.created_at,
        )
        for r in rows
    ]

