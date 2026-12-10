"""Authentication endpoints."""

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession, PasswordChangeUser
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    UserSummary,
)
from app.services import auth as auth_service
from app.services.accounts import user_summary

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(db: Session, bundle: auth_service.TokenBundle) -> TokenResponse:
    return TokenResponse(
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
        expires_in=bundle.expires_in,
        user=user_summary(db, bundle.identity.account),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    """Authenticate and issue an access token plus a rotating refresh token."""
    bundle = auth_service.login(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return _token_response(db, bundle)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, request: Request, db: DbSession) -> TokenResponse:
    """Rotate a refresh token and issue a fresh access token."""
    bundle = auth_service.rotate_refresh_token(
        db,
        payload.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return _token_response(db, bundle)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, db: DbSession) -> Response:
    """Revoke a refresh token. Always succeeds to avoid token enumeration."""
    auth_service.logout(db, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserSummary)
def me(current_user: PasswordChangeUser, db: DbSession) -> UserSummary:
    """Return the authenticated account and its roles."""
    return user_summary(db, current_user.account)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    current_user: PasswordChangeUser,
    db: DbSession,
) -> Response:
    """Change the caller's password and invalidate all existing sessions."""
    auth_service.change_password(
        db,
        current_user,
        payload.current_password,
        payload.new_password,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
