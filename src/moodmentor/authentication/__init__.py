"""Authentication and security package."""

from moodmentor.authentication.auth_service import AuthService
from moodmentor.authentication.jwt_handler import (
    TOKEN_BLOCKLIST,
    create_access_token,
    decode_access_token,
    revoke_access_token,
)
from moodmentor.authentication.security import (
    hash_password,
    validate_password_strength,
    verify_password,
)

__all__ = [
    "AuthService",
    "TOKEN_BLOCKLIST",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "revoke_access_token",
    "validate_password_strength",
    "verify_password",
]

