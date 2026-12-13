"""Password hashing and validation using bcrypt."""

from __future__ import annotations

import bcrypt

from moodmentor.exceptions import ValidationError


def validate_password_strength(password: str) -> str:
    """Enforce baseline password requirements without logging the password."""
    if not isinstance(password, str) or len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise ValidationError("Password cannot exceed 72 UTF-8 bytes.")
    return password


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt with a fresh salt."""
    validated = validate_password_strength(password)
    hashed = bcrypt.hashpw(validated.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False

