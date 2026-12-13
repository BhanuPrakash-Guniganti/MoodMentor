"""Authentication and account management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from moodmentor.api.admin_schemas import ChangePasswordRequest
from moodmentor.api.dependencies import enforce_rate_limit, get_current_token, get_current_user
from moodmentor.api.schemas import (
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserResponse,
)
from moodmentor.authentication.auth_service import AuthService
from moodmentor.database.connection import get_db_session
from moodmentor.database.models import User
from moodmentor.database.repositories import UserRepository
from moodmentor.exceptions import ConflictError

router = APIRouter(tags=["Authentication"])


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        created_at=user.created_at,
        consent_store_text=user.consent_store_text,
        consent_analytics=user.consent_analytics,
        preferred_categories=list(user.preferred_categories or []),
        account_status=user.account_status,
        role=user.role,  # type: ignore[arg-type]
    )


@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Register a new user account",
)
def register(payload: RegisterRequest, db: Session = Depends(get_db_session)) -> UserResponse:
    service = AuthService(db)
    user = service.register_user(
        email=payload.email,
        password=payload.password,
        consent_store_text=payload.consent_store_text,
        consent_analytics=payload.consent_analytics,
        preferred_categories=payload.preferred_categories,
    )
    return _to_user_response(user)


@router.post(
    "/auth/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Authenticate and issue a JWT access token",
)
def login(payload: LoginRequest, db: Session = Depends(get_db_session)) -> TokenResponse:
    service = AuthService(db)
    user, token, expires_in = service.authenticate_user(
        email=payload.email,
        password=payload.password,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_user_response(user),
    )


@router.post(
    "/auth/logout",
    response_model=MessageResponse,
    summary="Revoke the current JWT access token",
)
def logout(
    token: str = Depends(get_current_token),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    AuthService(db).logout_token(token, user=current_user)
    return MessageResponse(message="Logged out successfully.")


@router.get("/auth/me", response_model=UserResponse, summary="Get authenticated user profile")
def read_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _to_user_response(current_user)


@router.patch(
    "/auth/preferences",
    response_model=UserResponse,
    summary="Update consent and well-being recommendation preferences",
)
def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> UserResponse:
    updated = AuthService(db).update_user_preferences(
        current_user,
        consent_store_text=payload.consent_store_text,
        consent_analytics=payload.consent_analytics,
        preferred_categories=payload.preferred_categories,
    )
    return _to_user_response(updated)


@router.post(
    "/auth/change-password",
    response_model=MessageResponse,
    summary="Securely change the authenticated account's password",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    AuthService(db).change_password(
        current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return MessageResponse(message="Password updated successfully.")


@router.delete(
    "/account",
    response_model=MessageResponse,
    summary="Permanently delete user account and all associated records",
)
def delete_account(
    token: str = Depends(get_current_token),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> MessageResponse:
    if current_user.role == "admin" and UserRepository(db).count_active_admins() <= 1:
        raise ConflictError("Cannot delete the last active administrator account.")
    service = AuthService(db)
    service.logout_token(token, user=current_user)
    service.delete_account(current_user)
    return MessageResponse(message="Account and all associated records deleted.")

