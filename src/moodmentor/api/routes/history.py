"""Analysis history, trends, exports, and deletion routes."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from moodmentor.api.dependencies import get_current_user
from moodmentor.api.schemas import (
    EmotionBlock,
    FeedbackSummaryResponse,
    HistoryItem,
    HistoryResponse,
    MessageResponse,
    ModelInfoBlock,
    SentimentBlock,
    TrendsResponse,
)
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import EmotionLog, User
from moodmentor.database.repositories import AnalysisRepository, RecommendationRepository
from moodmentor.exceptions import NotFoundError
from moodmentor.reports.csv_export import export_analyses_to_csv

router = APIRouter(tags=["History & Reports"])


def _log_to_history_item(log: EmotionLog) -> HistoryItem:
    scores = log.sentiment_scores or {}
    preview = None
    text_stored = False
    source_type = "api"
    if log.entry is not None:
        text_stored = log.entry.text_stored
        source_type = log.entry.source_type
        if log.entry.original_text:
            preview = log.entry.original_text[:160]

    return HistoryItem(
        analysis_id=log.id,
        entry_id=log.entry_id,
        source_type=source_type,
        text_stored=text_stored,
        text_preview=preview,
        sentiment=SentimentBlock(
            label=log.sentiment_label,  # type: ignore[arg-type]
            positive=float(scores.get("positive", 0.0)),
            negative=float(scores.get("negative", 0.0)),
            neutral=float(scores.get("neutral", 0.0)),
            compound=float(scores.get("compound", 0.0)),
        ),
        emotions=[EmotionBlock(**e) for e in (log.predicted_emotions or [])],
        all_emotion_scores=dict(log.confidence_scores or {}),
        intensity=log.intensity_estimate,
        is_low_confidence=log.is_low_confidence,
        model=ModelInfoBlock(name=log.model_name, version=log.model_version),
        created_at=log.created_at,
    )


@router.get("/history", response_model=HistoryResponse, summary="Get authenticated user analysis history")
def get_history(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    emotion: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> HistoryResponse:
    rows, total = AnalysisRepository(db).list_user_history(
        current_user.id,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
        sentiment=sentiment,
        emotion=emotion,
        search_query=search,
    )
    return HistoryResponse(
        items=[_log_to_history_item(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/history/trends", response_model=TrendsResponse, summary="Get emotional trend aggregations")
def get_trends(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> TrendsResponse:
    filters = [EmotionLog.user_id == current_user.id]
    if start_date is not None:
        filters.append(EmotionLog.created_at >= start_date)
    if end_date is not None:
        filters.append(EmotionLog.created_at <= end_date)

    rows = list(
        db.execute(
            select(
                EmotionLog.id,
                EmotionLog.created_at,
                EmotionLog.sentiment_label,
                EmotionLog.sentiment_scores,
                EmotionLog.predicted_emotions,
            )
            .where(*filters)
            .order_by(EmotionLog.created_at.asc())
            .limit(1000)
        ).all()
    )
    sentiment_counter: Counter[str] = Counter()
    emotion_counter: Counter[str] = Counter()
    timeline: list[dict[str, Any]] = []

    for log_id, created_at, sentiment_label, sentiment_scores, predicted_emotions in rows:
        sentiment_counter[sentiment_label] += 1
        top_emotion = predicted_emotions[0]["label"] if predicted_emotions else "none"
        for emo in predicted_emotions or []:
            emotion_counter[str(emo["label"])] += 1

        timeline.append(
            {
                "analysis_id": log_id,
                "created_at": created_at.isoformat(),
                "sentiment": sentiment_label,
                "compound": float((sentiment_scores or {}).get("compound", 0.0)),
                "primary_emotion": top_emotion,
            }
        )

    fb_summary = RecommendationRepository(db).get_feedback_summary(current_user.id)
    return TrendsResponse(
        total_analyses=len(rows),
        sentiment_counts=dict(sentiment_counter),
        emotion_counts=dict(emotion_counter),
        timeline=timeline,
        feedback_summary=FeedbackSummaryResponse(**fb_summary),
    )


@router.get("/history/export/csv", summary="Export authenticated user history as CSV")
def export_history_csv(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> Response:
    rows, _ = AnalysisRepository(db).list_user_history(
        current_user.id,
        limit=1000,
        offset=0,
        start_date=start_date,
        end_date=end_date,
    )
    serialized = [_log_to_history_item(r).model_dump(mode="json") for r in rows]
    csv_bytes = export_analyses_to_csv(serialized)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="moodmentor_history.csv"'},
    )


@router.get("/history/export/pdf", summary="Export authenticated user history as PDF")
def export_history_pdf(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> Response:
    from moodmentor.reports.pdf_export import export_analyses_to_pdf

    rows, _ = AnalysisRepository(db).list_user_history(
        current_user.id,
        limit=500,
        offset=0,
        start_date=start_date,
        end_date=end_date,
    )
    serialized = [_log_to_history_item(r).model_dump(mode="json") for r in rows]
    pdf_bytes = export_analyses_to_pdf(serialized, user_email=current_user.email)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="moodmentor_report.pdf"'},
    )


@router.delete(
    "/history/{analysis_id}",
    response_model=MessageResponse,
    summary="Delete a single analysis record and any linked text/recommendations",
)
def delete_history_item(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    deleted = AnalysisRepository(db).delete_user_analysis(current_user.id, analysis_id)
    if not deleted:
        raise NotFoundError("Analysis record not found for this account.")
    return MessageResponse(message="Analysis record deleted.")

