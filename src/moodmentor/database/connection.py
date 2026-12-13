"""SQLAlchemy engine, session factory, and database health utilities."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from moodmentor.config import get_settings
from moodmentor.exceptions import DatabaseUnavailableError


def _create_engine_for_url(database_url: str) -> Engine:
    connect_args: dict = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    elif database_url.startswith("postgresql"):
        connect_args["connect_timeout"] = 3

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()
    return engine


@lru_cache(maxsize=4)
def get_engine(database_url: str | None = None) -> Engine:
    """Return a cached SQLAlchemy Engine for the configured or provided database URL."""
    url = database_url or get_settings().database_url
    return _create_engine_for_url(url)


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Return a SQLAlchemy sessionmaker bound to the configured engine."""
    engine = get_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except OperationalError as exc:
        session.rollback()
        raise DatabaseUnavailableError(
            "Database connection failed. Ensure your configured database is running "
            "(or configure DATABASE_URL in .env) and run `alembic upgrade head`."
        ) from exc
    except SQLAlchemyError as exc:
        session.rollback()
        raise DatabaseUnavailableError(f"Database operation failed: {exc.__class__.__name__}") from exc
    finally:
        session.close()


def check_database_health(database_url: str | None = None) -> bool:
    """Verify database connectivity with a lightweight SELECT 1 probe."""
    try:
        engine = get_engine(database_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def reset_engine_cache() -> None:
    """Dispose cached engines (primarily for test isolation)."""
    get_engine.cache_clear()

