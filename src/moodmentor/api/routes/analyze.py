"""Text and batch file analysis routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from moodmentor.api.dependencies import enforce_rate_limit, get_current_user
from moodmentor.api.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    BatchAnalyzeResponse,
    EmotionBlock,
    IntensityBlock,
    ModelInfoBlock,
    PreprocessingSummaryBlock,
    SentimentBlock,
)
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import User
from moodmentor.database.repositories import AnalysisRepository, AuditAndSecurityRepository
from moodmentor.exceptions import MoodMentorError, UnsupportedFileError
from moodmentor.ingestion.file_upload import ingest_csv_bytes, ingest_txt_bytes
from moodmentor.ingestion.text_input import ingest_text

# Lazy-loaded analysis functions (populated on first request unless monkeypatched in tests)
predict_emotions = None
predict_emotions_batch = None
analyze_entry_sentiment = None


def _resolve_analyze_entry_sentiment():
    if analyze_entry_sentiment is not None:
        return analyze_entry_sentiment
    from moodmentor.sentiment.sentiment_service import analyze_entry_sentiment as _fn

    return _fn


def _resolve_predict_emotions():
    if predict_emotions is not None:
        return predict_emotions
    from moodmentor.emotion.emotion_service import predict_emotions as _fn

    return _fn


def _resolve_predict_emotions_batch():
    if predict_emotions_batch is not None:
        return predict_emotions_batch
    from moodmentor.emotion.emotion_service import predict_emotions_batch as _fn

    return _fn

router = APIRouter(tags=["Analysis"])


def _run_and_optionally_persist(
    *,
    text: str,
    model: Literal["distilbert", "bert"],
    save_history: bool,
    source_type: Literal["text", "txt", "csv", "api"],
    current_user: User,
    db: Session,
    precomputed_emotion=None,
    precomputed_sentiment=None,
    precomputed_entry=None,
) -> AnalyzeResponse:
    entry = precomputed_entry or ingest_text(text, source_type=source_type)
    sentiment_report = precomputed_sentiment or _resolve_analyze_entry_sentiment()(entry)

    emotion_result = precomputed_emotion or _resolve_predict_emotions()(
        sentiment_report.preprocessing.cleaned_text,
        model_name=model,
        vader_compound=sentiment_report.compound_score,
    )

    sentiment_dict = {
        "positive": sentiment_report.positive_score,
        "negative": sentiment_report.negative_score,
        "neutral": sentiment_report.neutral_score,
        "compound": sentiment_report.compound_score,
    }
    predicted_list = [e.model_dump() for e in emotion_result.emotions]
    intensity_dict = emotion_result.intensity.model_dump()

    should_save = bool(save_history and current_user.consent_analytics)
    # Explicit user storage consent is authoritative; global config never forces raw-text retention.
    should_store_text = bool(should_save and current_user.consent_store_text)

    created_at = datetime.now(UTC)
    analysis_id = str(uuid.uuid4())

    if should_save:
        log = AnalysisRepository(db).create_analysis(
            user_id=current_user.id,
            original_text=entry.text,
            store_text=should_store_text,
            source_type=source_type,
            sentiment_label=sentiment_report.sentiment_label,
            sentiment_scores=sentiment_dict,
            predicted_emotions=predicted_list,
            confidence_scores=emotion_result.all_scores,
            intensity_estimate=intensity_dict,
            is_low_confidence=emotion_result.is_low_confidence,
            model_name=emotion_result.model_name,
            model_version=emotion_result.model_version,
        )
        analysis_id = log.id
        created_at = log.created_at

    return AnalyzeResponse(
        analysis_id=analysis_id,
        sentiment=SentimentBlock(
            label=sentiment_report.sentiment_label,
            positive=sentiment_report.positive_score,
            negative=sentiment_report.negative_score,
            neutral=sentiment_report.neutral_score,
            compound=sentiment_report.compound_score,
        ),
        emotions=[EmotionBlock(**item) for item in predicted_list],
        all_emotion_scores=emotion_result.all_scores,
        is_low_confidence=emotion_result.is_low_confidence,
        confidence_note=emotion_result.confidence_note,
        intensity=IntensityBlock(**intensity_dict),
        model=ModelInfoBlock(
            name=emotion_result.model_name,
            version=emotion_result.model_version,
        ),
        preprocessing=PreprocessingSummaryBlock(
            cleaned_text=sentiment_report.preprocessing.cleaned_text,
            tokens=sentiment_report.preprocessing.tokens,
            filtered_tokens=sentiment_report.preprocessing.filtered_tokens,
            lemmatized_text=sentiment_report.preprocessing.lemmatized_text,
        ),
        recommendations_available=True,
        saved_to_history=should_save,
        text_stored=should_store_text,
        created_at=created_at,
        status=emotion_result.status,
    )


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Analyze sentiment and emotions for a submitted text entry",
)
def analyze_text(
    payload: AnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> AnalyzeResponse:
    return _run_and_optionally_persist(
        text=payload.text,
        model=payload.model,
        save_history=payload.save_history,
        source_type=payload.source_type,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/analyze/upload",
    response_model=BatchAnalyzeResponse,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Upload and batch-analyze a UTF-8 TXT or CSV file",
)
async def analyze_upload(
    file: UploadFile = File(...),
    model: Literal["distilbert", "bert"] = Form("distilbert"),
    text_column: str = Form("text"),
    save_history: bool = Form(True),
    split_txt_lines: bool = Form(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> BatchAnalyzeResponse:
    raw_bytes = await file.read()
    filename = file.filename or "upload"
    lowered = filename.lower()

    try:
        if lowered.endswith(".txt"):
            batch = ingest_txt_bytes(raw_bytes, filename, split_lines=split_txt_lines)
            source_type: Literal["txt", "csv"] = "txt"
        elif lowered.endswith(".csv"):
            batch = ingest_csv_bytes(raw_bytes, filename, text_column=text_column)
            source_type = "csv"
        else:
            raise UnsupportedFileError("Only .txt and .csv file uploads are supported.")
    except MoodMentorError as exc:
        AuditAndSecurityRepository(db).record_security_event(
            event_type="file_upload_error",
            severity="warning",
            actor_email=current_user.email,
            detail=f"File upload validation failed ({exc.code}).",
            metadata={"error_code": exc.code, "extension": filename.rsplit(".", 1)[-1].lower() if "." in filename else "none"},
        )
        raise

    sentiment_fn = _resolve_analyze_entry_sentiment()
    sentiment_reports = [sentiment_fn(entry) for entry in batch.entries]
    cleaned_texts = [rep.preprocessing.cleaned_text for rep in sentiment_reports]
    compounds = [rep.compound_score for rep in sentiment_reports]
    emotion_results = _resolve_predict_emotions_batch()(
        cleaned_texts,
        model_name=model,
        vader_compounds=compounds,
    )

    items = [
        _run_and_optionally_persist(
            text=entry.text,
            model=model,
            save_history=save_history,
            source_type=source_type,
            current_user=current_user,
            db=db,
            precomputed_emotion=emo,
            precomputed_sentiment=sent,
            precomputed_entry=entry,
        )
        for entry, sent, emo in zip(batch.entries, sentiment_reports, emotion_results)
    ]

    return BatchAnalyzeResponse(
        items=items,
        skipped_rows=batch.skipped_rows,
        total_rows=batch.total_rows,
        valid_count=batch.valid_count,
        skipped_count=batch.skipped_count,
        warnings=batch.warnings,
    )

