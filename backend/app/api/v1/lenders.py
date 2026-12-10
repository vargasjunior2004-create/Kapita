"""Platform-administrator tenant management."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import DbSession, PlatformAdmin
from app.schemas.lenders import (
    LenderCreate,
    LenderCreated,
    LenderStatusUpdate,
    LenderSummary,
    OwnerSummary,
)
from app.services.accounts import (
    create_lender_with_owner,
    list_lenders,
    update_lender_status,
)

router = APIRouter(prefix="/lenders", tags=["lenders"])


@router.post("", response_model=LenderCreated, status_code=201)
def create_lender(
    payload: LenderCreate,
    current_user: PlatformAdmin,
    db: DbSession,
) -> LenderCreated:
    """Create a lender together with its first owner account."""
    lender, owner = create_lender_with_owner(db, current_user, payload)
    return LenderCreated(
        lender=LenderSummary.model_validate(lender),
        owner=OwnerSummary.model_validate(owner),
    )


@router.get("", response_model=list[LenderSummary])
def get_lenders(current_user: PlatformAdmin, db: DbSession) -> list[LenderSummary]:
    """List lender tenants. No private financial data is exposed."""
    return [LenderSummary.model_validate(lender) for lender in list_lenders(db, current_user)]


@router.patch("/{lender_id}/status", response_model=LenderSummary)
def patch_lender_status(
    lender_id: UUID,
    payload: LenderStatusUpdate,
    current_user: PlatformAdmin,
    db: DbSession,
) -> LenderSummary:
    """Activate, deactivate or suspend a lender."""
    lender = update_lender_status(db, current_user, lender_id, payload)
    return LenderSummary.model_validate(lender)
