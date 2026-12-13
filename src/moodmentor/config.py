"""Application configuration loaded from environment variables and `.env`."""

from __future__ import annotations

import logging
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_PLACEHOLDERS = {
    "",
    "replace-with-a-secure-secret",
    "replace-with-a-secure-random-secret-key-at-least-32-chars",
    "changeme",
    "secret",
}


class Settings(BaseSettings):
    """Typed application configuration backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "MoodMentor"
    log_level: str = "INFO"

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://moodmentor:moodmentor_dev_password@localhost:5432/moodmentor"
    )

    # Authentication
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-before-production-32chars"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=10080)

    # NLP & ML models
    model_name: Literal["distilbert", "bert"] = "distilbert"
    model_path: Path = Path("models")
    distilbert_model_id: str = "bhadresh-savani/distilbert-base-uncased-emotion"
    bert_model_id: str = "bhadresh-savani/bert-base-uncased-emotion"
    spacy_model: str = "en_core_web_sm"
    emotion_confidence_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    emotion_low_confidence_floor: float = Field(default=0.40, ge=0.0, le=1.0)

    # Privacy & runtime
    store_original_text: bool = False
    enable_demo_mode: bool = True

    # Server & limits
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_base_url: str = "http://127.0.0.1:8000"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8501", "http://127.0.0.1:8501"]
    )
    streamlit_port: int = Field(default=8501, ge=1, le=65535)
    rate_limit_requests_per_minute: int = Field(default=60, ge=1)
    max_text_length: int = Field(default=10000, ge=50, le=100000)
    max_upload_size_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)

    @field_validator("jwt_secret_key")
    @classmethod
    def _validate_secret_length(cls, value: str) -> str:
        if len(value.strip()) < 16:
            raise ValueError("JWT_SECRET_KEY must be at least 16 characters long.")
        return value

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        if self.app_env == "production":
            lowered = self.jwt_secret_key.strip().lower()
            if lowered in _INSECURE_JWT_PLACEHOLDERS or "dev-only" in lowered:
                raise ValueError(
                    "In production (APP_ENV=production), JWT_SECRET_KEY must be set to a "
                    "strong, non-default secret."
                )
            if self.enable_demo_mode:
                warnings.warn(
                    "ENABLE_DEMO_MODE is enabled while APP_ENV=production; consider disabling it.",
                    UserWarning,
                    stacklevel=2,
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear cached settings (primarily for tests that modify environment variables)."""
    get_settings.cache_clear()


def configure_logging(level: str | None = None) -> logging.Logger:
    """Configure application-wide safe logging without leaking sensitive journal text."""
    settings = get_settings()
    resolved_level = getattr(logging, (level or settings.log_level).upper(), logging.INFO)
    logging.basicConfig(
        level=resolved_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    return logging.getLogger("moodmentor")

