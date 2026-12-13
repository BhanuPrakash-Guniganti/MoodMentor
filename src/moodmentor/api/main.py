"""FastAPI application entrypoint and exception handling."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from moodmentor import __version__
from moodmentor.api.routes import admin, analyze, auth, health, history, recommend
from moodmentor.config import configure_logging, get_settings
from moodmentor.exceptions import MoodMentorError

logger = logging.getLogger("moodmentor.api")


def _warmup_nlp_pipeline(model_name: str, spacy_model: str) -> None:
    """Preload VADER, spaCy, and default transformer weights in background on startup."""
    try:
        from moodmentor.emotion.model_loader import load_emotion_model
        from moodmentor.preprocessing.lemmatizer import load_spacy_model
        from moodmentor.sentiment.vader_analyzer import get_vader_analyzer

        get_vader_analyzer()
        load_spacy_model(spacy_model)
        load_emotion_model(model_name)  # type: ignore[arg-type]
        logger.info("Background NLP/emotion model warmup completed (%s).", model_name)
    except Exception as exc:
        logger.warning("Background model warmup skipped: %s", exc.__class__.__name__)


def create_app() -> FastAPI:
    """Create and configure the MoodMentor FastAPI application."""
    configure_logging()
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.app_env != "test":
            threading.Thread(
                target=_warmup_nlp_pipeline,
                args=(settings.model_name, settings.spacy_model),
                daemon=True,
                name="moodmentor-warmup",
            ).start()
        yield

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

