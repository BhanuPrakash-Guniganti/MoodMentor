"""Authentication and user-account lifecycle service."""

from __future__ import annotations

from sqlalchemy.orm import Session

from moodmentor.authentication.jwt_handler import create_access_token, revoke_access_token
from moodmentor.authentication.security import hash_password, verify_password
from moodmentor.database.models import User
from moodmentor.database.repositories import AuditAndSecurityRepository, UserRepository
from moodmentor.exceptions import AuthenticationError, ConflictError, ValidationError


class AuthService:
    """Coordinates user registration, login, token validation, and account deletion."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = UserRepository(session)
        self.audit_repo = AuditAndSecurityRepository(session)

    def register_user(
        self,
        *,
        email: str,
        password: str,
        consent_store_text: bool = False,
        consent_analytics: bool = True,
        preferred_categories: list[str] | None = None,
    ) -> User:
        existing = self.repo.get_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        password_hash = hash_password(password)
        # Public registration strictly enforces role='user'.
        return self.repo.create(
            email=email,
            password_hash=password_hash,
            consent_store_text=consent_store_text,
            consent_analytics=consent_analytics,
            preferred_categories=preferred_categories,
            role="user",
        )

    def create_admin_user(self, *, email: str, password: str) -> User:
        """Controlled bootstrap helper to create an administrator account."""
        normalized_email = email.strip().lower()
        if not normalized_email or "@" not in normalized_email:
            raise ValidationError("Provide a valid administrator email address.")
        existing = self.repo.get_by_email(normalized_email)
        if existing is not None:
            if existing.role == "admin":
                raise ConflictError("An administrator account with this email already exists.")
            raise ConflictError(
                "An account with this email already exists as a regular user; "
                "use a separate administrator email."
            )

        password_hash = hash_password(password)
        admin = self.repo.create(
            email=normalized_email,
            password_hash=password_hash,
            consent_store_text=False,
            consent_analytics=False,
            preferred_categories=[],
            role="admin",
        )
        self.audit_repo.record_audit(
            actor_user_id=admin.id,
            actor_email=admin.email,
            action="admin_created",
            target_type="user",
            target_id=admin.id,
            details={"bootstrap": True, "role": "admin"},
        )
        return admin

    def authenticate_user(self, *, email: str, password: str) -> tuple[User, str, int]:
        user = self.repo.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            self.audit_repo.record_security_event(
                event_type="failed_login",
                severity="warning",
                actor_email=email,
                detail="Failed login attempt with invalid credentials.",
            )
            raise AuthenticationError("Incorrect email or password.")
        if user.account_status != "active":
            self.audit_repo.record_security_event(
                event_type="blocked_login",
                severity="warning",
                actor_email=user.email,
                detail=f"Login blocked because account status is '{user.account_status}'.",
            )
            raise AuthenticationError("Account is not active.")
        token, expires_in = create_access_token(
            subject=user.id,
            email=user.email,
            role=user.role,
            token_version=int(user.token_version or 0),
        )
        if user.role == "admin":
            self.audit_repo.record_audit(
                actor_user_id=user.id,
                actor_email=user.email,
                action="admin_login",
                target_type="session",
                target_id=user.id,
                details={"role": "admin"},
            )
        return user, token, expires_in

    def logout_token(self, token: str, user: User | None = None) -> None:
        revoke_access_token(token)
        if user is not None and user.role == "admin":
            self.audit_repo.record_audit(
                actor_user_id=user.id,
                actor_email=user.email,
                action="admin_logout",
                target_type="session",
                target_id=user.id,
                details={"role": "admin"},
            )

    def change_password(self, user: User, *, current_password: str, new_password: str) -> User:
        if not verify_password(current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect.")
        if current_password == new_password:
            raise ValidationError("New password must differ from current password.")
        new_hash = hash_password(new_password)
        updated = self.repo.update_password_hash(user, new_hash)
        if user.role == "admin":
            self.audit_repo.record_audit(
                actor_user_id=user.id,
                actor_email=user.email,
                action="admin_password_changed",
                target_type="user",
                target_id=user.id,
                details={},
            )
        return updated

    def update_user_preferences(
        self,
        user: User,
        *,
        consent_store_text: bool | None = None,
        consent_analytics: bool | None = None,
        preferred_categories: list[str] | None = None,
    ) -> User:
        return self.repo.update_preferences(
            user,
            consent_store_text=consent_store_text,
            consent_analytics=consent_analytics,
            preferred_categories=preferred_categories,
        )

    def delete_account(self, user: User) -> None:
        self.repo.delete_user(user)

