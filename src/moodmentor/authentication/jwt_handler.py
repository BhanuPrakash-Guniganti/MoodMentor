"""JWT token creation, verification, and revocation tracking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any

from jose import ExpiredSignatureError, JWTError, jwt

from moodmentor.config import get_settings
from moodmentor.exceptions import AuthenticationError


class TokenBlocklist:
    """In-memory JTI revocation store for explicit logout support."""

    def __init__(self) -> None:
        self._revoked: dict[str, datetime] = {}
        self._lock = Lock()

    def revoke(self, jti: str, expires_at: datetime) -> None:
        with self._lock:
            self._prune_expired()
            self._revoked[jti] = expires_at

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            self._prune_expired()
            return jti in self._revoked

    def clear(self) -> None:
        with self._lock:
            self._revoked.clear()

    def _prune_expired(self) -> None:
        now = datetime.now(UTC)
        expired = [token_id for token_id, exp in self._revoked.items() if exp <= now]
        for token_id in expired:
            del self._revoked[token_id]


TOKEN_BLOCKLIST = TokenBlocklist()


def create_access_token(
    *,
    subject: str,
    email: str,
    role: str = "user",
    token_version: int = 0,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    now = datetime.now(UTC)
    expire = now + delta
    payload: dict[str, Any] = {
        "sub": subject,
        "email": email,
        "role": role,
        "ver": int(token_version),
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token, checking expiry and logout revocation."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired. Please log in again.") from exc
    except JWTError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    sub = payload.get("sub")
    jti = payload.get("jti")
    if not sub or not jti or payload.get("type") != "access":
        raise AuthenticationError("Invalid authentication token payload.")
    if TOKEN_BLOCKLIST.is_revoked(str(jti)):
        raise AuthenticationError("Session has been logged out. Please log in again.")
    return payload


def revoke_access_token(token: str) -> None:
    """Revoke a valid token's JTI on logout."""
    payload = decode_access_token(token)
    exp_ts = payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(int(exp_ts), tz=UTC)
        if exp_ts
        else datetime.now(UTC)
    )
    TOKEN_BLOCKLIST.revoke(str(payload["jti"]), expires_at)

