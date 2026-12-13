"""Account management endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AccountManager, DbSession, LenderOwner
from app.db.models.enums import RoleCode, UserStatus
from app.schemas.auth import UserSummary
from app.schemas.users import PasswordResetRequest, UserCreate, UserStatusUpdate
from app.services.accounts import (
    create_collector,
    list_users,
    reset_user_password,
    update_user_status,
    user_summary,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserSummary, status_code=201)
def create_user(
    payload: UserCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> UserSummary:
    """Create a collector inside the owner's tenant."""
    collector = create_collector(db, current_user, payload)
    return user_summary(db, collector)


@router.get("", response_model=list[UserSummary])
def get_users(
    current_user: AccountManager,
    db: DbSession,
    lender_id: UUID | None = None,
    role_code: RoleCode | None = None,
    query: str = Query(default="", max_length=255),
    status_filter: Annotated[UserStatus | None, Query(alias="status")] = None,
) -> list[UserSummary]:
    """List accounts visible to a platform admin or lender owner."""
    return list_users(
        db,
        current_user,
        lender_id=lender_id,
        role_code=role_code,
        query=query,
        status_filter=status_filter,
    )


@router.patch("/{user_id}/status", response_model=UserSummary)
def patch_user_status(
    user_id: UUID,
    payload: UserStatusUpdate,
    current_user: AccountManager,
    db: DbSession,
) -> UserSummary:
    """Activate, deactivate or suspend an account."""
    account = update_user_status(db, current_user, user_id, payload)
    return user_summary(db, account)


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def post_reset_password(
    user_id: UUID,
    payload: PasswordResetRequest,
    current_user: AccountManager,
    db: DbSession,
) -> Response:
    """Administratively reset a password and invalidate all sessions."""
    reset_user_password(db, current_user, user_id, payload.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
