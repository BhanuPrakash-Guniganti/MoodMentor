"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from moodmentor import __version__
from moodmentor.api.schemas import HealthResponse
from moodmentor.config import get_settings
from moodmentor.database.connection import check_database_health

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Check API and database health")
def health_check() -> HealthResponse:
    """Return service status, version, and database connectivity status."""
    settings = get_settings()
    db_ok = check_database_health()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=__version__,
        database_connected=db_ok,
        default_model=settings.model_name,
        demo_mode_enabled=settings.enable_demo_mode,
    )

