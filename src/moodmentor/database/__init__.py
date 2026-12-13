"""Database package exports."""

from moodmentor.database.connection import (
    check_database_health,
    get_db_session,
    get_engine,
    get_session_factory,
    reset_engine_cache,
)
from moodmentor.database.models import (
    AdminAuditLog,
    Base,
    EmotionLog,
    JournalEntry,
    ManagedRecommendation,
    Recommendation,
    RecommendationFeedback,
    SecurityEvent,
    SupportTicket,
    User,
)
from moodmentor.database.repositories import (
    AnalysisRepository,
    RecommendationRepository,
    UserRepository,
)

__all__ = [
    "AdminAuditLog",
    "AnalysisRepository",
    "Base",
    "EmotionLog",
    "JournalEntry",
    "ManagedRecommendation",
    "Recommendation",
    "RecommendationFeedback",
    "RecommendationRepository",
    "SecurityEvent",
    "SupportTicket",
    "User",
    "UserRepository",
    "check_database_health",
    "get_db_session",
    "get_engine",
    "get_session_factory",
    "reset_engine_cache",
]

