"""Shared pytest fixtures for MoodMentor test suites."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from moodmentor.api.dependencies import RATE_LIMITER
from moodmentor.api.main import create_app
from moodmentor.authentication.jwt_handler import TOKEN_BLOCKLIST
from moodmentor.config import reset_settings_cache
from moodmentor.database.connection import get_engine, get_session_factory, reset_engine_cache
from moodmentor.database.models import Base


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Configure an isolated SQLite database and clean runtime caches per test."""
    db_file = tmp_path / "test_moodmentor.db"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    monkeypatch.setenv("STORE_ORIGINAL_TEXT", "false")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "100")

    reset_settings_cache()
    reset_engine_cache()
    TOKEN_BLOCKLIST.clear()
    RATE_LIMITER.reset()

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    yield tmp_path

    engine.dispose()
    reset_engine_cache()
    reset_settings_cache()
    TOKEN_BLOCKLIST.clear()
    RATE_LIMITER.reset()


@pytest.fixture()
def db_session(isolated_env: Path) -> Generator[Session, None, None]:
    """Provide a clean SQLAlchemy session bound to the isolated test DB."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def api_client(isolated_env: Path) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test environment."""
    app = create_app()
    with TestClient(app) as client:
        yield client

