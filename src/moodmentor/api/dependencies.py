"""FastAPI dependencies for authentication, database sessions, and rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from moodmentor.authentication.jwt_handler import decode_access_token
from moodmentor.config import get_settings
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import User
from moodmentor.database.repositories import AuditAndSecurityRepository, UserRepository
from moodmentor.exceptions import (
    AuthenticationError,
    AuthorizationError,
    RateLimitExceededError,
)

_bearer_scheme = HTTPBearer(auto_error=False)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, max_requests: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise RateLimitExceededError()
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


RATE_LIMITER = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request) -> None:
    """Dependency enforcing per-client request rate limits."""
    settings = get_settings()
    client_host = request.client.host if request.client else "anonymous"
    RATE_LIMITER.check(client_host, settings.rate_limit_requests_per_minute)


def get_current_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """Extract raw Bearer token from Authorization header."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing or invalid Authorization header.")
    return credentials.credentials


def get_current_user(
    token: str = Depends(get_current_token),
    db: Session = Depends(get_db_session),
) -> User:
    """Resolve and verify the currently authenticated active User."""
    payload = decode_access_token(token)
    user_id = str(payload["sub"])
    user = UserRepository(db).get_by_id(user_id)
    if user is None or user.account_status != "active":
        raise AuthenticationError("User account no longer exists or is inactive.")
    token_ver = payload.get("ver")
    try:
        parsed_ver = int(token_ver) if token_ver is not None else None
    except (TypeError, ValueError):
        parsed_ver = None
    if parsed_ver is None or parsed_ver != int(user.token_version or 0):
        raise AuthenticationError(
            "Session is no longer valid after password update. Please log in again."
        )
    return user


def get_current_admin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> User:
    """Enforce server-side ADMIN role verification on protected Admin endpoints."""
    if current_user.role != "admin":
        AuditAndSecurityRepository(db).record_security_event(
            event_type="unauthorized_admin_access",
            severity="warning",
            actor_email=current_user.email,
            detail="Non-admin user attempted to access an admin endpoint.",
        )
        raise AuthorizationError("Administrator privileges are required.")
    return current_user

