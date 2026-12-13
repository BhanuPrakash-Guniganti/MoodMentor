"""FastAPI application entrypoint and exception handling."""

from __future__ import annotations

import logging
import threading
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from moodmentor import __version__
from moodmentor.api.routes import admin, analyze, auth, health, history, recommend
from moodmentor.config import configure_logging, get_settings
from moodmentor.exceptions import MoodMentorError

logger = logging.getLogger("moodmentor.api")

_WARMUP_LOCK = threading.Lock()
_WARMUP_DONE = threading.Event()
_WARMUP_STATE: dict[str, Any] = {
    "status": "pending",
    "model_name": None,
    "duration_ms": None,
    "error": None,
}


def get_warmup_status() -> dict[str, Any]:
    """Return thread-safe snapshot of background ML/NLP warmup status."""
    with _WARMUP_LOCK:
        return dict(_WARMUP_STATE)


def _warmup_nlp_pipeline(model_name: str, spacy_model: str) -> None:
    """Preload and prime VADER, spaCy, NLTK corpora, and default transformer model."""
    with _WARMUP_LOCK:
        if _WARMUP_STATE["status"] == "completed":
            _WARMUP_DONE.set()
            return
        _WARMUP_STATE["status"] = "running"
        _WARMUP_STATE["model_name"] = model_name
        _WARMUP_STATE["error"] = None

    t0 = time.perf_counter()
    try:
        from moodmentor.emotion.emotion_service import predict_emotions
        from moodmentor.emotion.model_loader import load_emotion_model
        from moodmentor.preprocessing import preprocess_text
        from moodmentor.preprocessing.lemmatizer import load_spacy_model
        from moodmentor.sentiment.vader_analyzer import get_vader_analyzer

        get_vader_analyzer()
        load_spacy_model(spacy_model)
        preprocess_text("Warmup emotional check.")
        load_emotion_model(model_name)  # type: ignore[arg-type]
        predict_emotions("Warmup emotional check.", model_name=model_name)

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        with _WARMUP_LOCK:
            _WARMUP_STATE["status"] = "completed"
            _WARMUP_STATE["duration_ms"] = duration_ms
        logger.info("Background NLP/emotion warmup completed (%s) in %.1f ms.", model_name, duration_ms)
    except Exception as exc:
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        with _WARMUP_LOCK:
            _WARMUP_STATE["status"] = "skipped"
            _WARMUP_STATE["duration_ms"] = duration_ms
            _WARMUP_STATE["error"] = exc.__class__.__name__
        logger.warning("Background model warmup skipped: %s", exc.__class__.__name__)
    finally:
        _WARMUP_DONE.set()


def create_app() -> FastAPI:
    """Create and configure the MoodMentor FastAPI application."""
    configure_logging()
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        warmup_timer: threading.Timer | None = None
        if settings.app_env != "test":
            # Start background warmup immediately after ASGI /health readiness binds without blocking startup.
            warmup_timer = threading.Timer(
                0.05,
                _warmup_nlp_pipeline,
                args=(settings.model_name, settings.spacy_model),
            )
            warmup_timer.daemon = True
            warmup_timer.name = "moodmentor-warmup"
            warmup_timer.start()
        try:
            yield
        finally:
            if warmup_timer is not None:
                warmup_timer.cancel()

    application = FastAPI(
        title="MoodMentor API",
        version=__version__,
        description=(
            "REST API for MoodMentor — an emotional-tone analysis and well-being "
            "decision-support prototype. Not a medical or diagnostic tool."
        ),
        lifespan=lifespan,
    )

    allow_credentials = "*" not in settings.cors_origins
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(MoodMentorError)
    async def handle_domain_error(_request: Request, exc: MoodMentorError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "detail": exc.message},
        )

    @application.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Database error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=503,
            content={
                "error": "database_unavailable",
                "detail": "Database service is currently unavailable.",
            },
        )

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(analyze.router)
    application.include_router(recommend.router)
    application.include_router(history.router)
    application.include_router(admin.router)

    logger.info("Initialized %s API in %s mode", settings.app_name, settings.app_env)
    return application


app = create_app()

