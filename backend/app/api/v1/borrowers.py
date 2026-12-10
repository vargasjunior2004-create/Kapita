"""Borrower management and portal provisioning endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import (
    BorrowerPortalUser,
    BorrowerReader,
    DbSession,
    LenderOwner,
    LenderStaff,
)
from app.schemas.borrowers import (
    BorrowerCreate,
    BorrowerPortalAccountCreate,
    BorrowerPortalAccountCreated,
    BorrowerSearchPage,
    BorrowerSummary,
    BorrowerUpdate,
)
from app.services.borrowers import (
    borrower_summary,
    create_borrower,
    get_borrower_for_portal_user,
    get_borrower_for_read,
    list_borrowers,
    provision_portal_account,
    search_borrowers,
    update_borrower,
)

router = APIRouter(prefix="/borrowers", tags=["borrowers"])


@router.get("/me", response_model=BorrowerSummary)
def get_my_borrower(
    current_user: BorrowerPortalUser,
    db: DbSession,
) -> BorrowerSummary:
    """Return the borrower linked to the authenticated portal account."""
    borrower = get_borrower_for_portal_user(db, current_user)
    return borrower_summary(db, borrower, include_portal=False)


@router.get("", response_model=list[BorrowerSummary])
def get_borrowers(
    current_user: LenderStaff,
    db: DbSession,
) -> list[BorrowerSummary]:
    """List borrowers visible to the owner or to an assigned collector."""
    return list_borrowers(db, current_user)


@router.get("/search", response_model=BorrowerSearchPage)
def get_borrower_search(
    current_user: LenderStaff,
    db: DbSession,
    field: Literal["name", "document", "phone"] = "name",
    query: str = Query(default="", max_length=255),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> BorrowerSearchPage:
    """Search visible borrowers without loading the complete list."""
    return search_borrowers(
        db, current_user, field=field, query=query, page=page, page_size=page_size
    )


@router.post("", response_model=BorrowerSummary, status_code=status.HTTP_201_CREATED)
def post_borrower(
    payload: BorrowerCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> BorrowerSummary:
    """Create a borrower inside the owner's tenant."""
    borrower = create_borrower(db, current_user, payload)
    return borrower_summary(db, borrower, include_portal=True)


@router.get("/{borrower_id}", response_model=BorrowerSummary)
def get_borrower(
    borrower_id: UUID,
    current_user: BorrowerReader,
    db: DbSession,
) -> BorrowerSummary:
    """Return a borrower visible to an owner, assigned collector or the borrower."""
    borrower = get_borrower_for_read(db, current_user, borrower_id)
    return borrower_summary(db, borrower, include_portal=current_user.is_lender_owner)


@router.patch("/{borrower_id}", response_model=BorrowerSummary)
def patch_borrower(
    borrower_id: UUID,
    payload: BorrowerUpdate,
    current_user: LenderOwner,
    db: DbSession,
) -> BorrowerSummary:
    """Update a borrower profile or status."""
    borrower = update_borrower(db, current_user, borrower_id, payload)
    return borrower_summary(db, borrower, include_portal=True)


@router.post(
    "/{borrower_id}/portal-account",
    response_model=BorrowerPortalAccountCreated,
    status_code=status.HTTP_201_CREATED,
)
def post_borrower_portal_account(
    borrower_id: UUID,
    payload: BorrowerPortalAccountCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> BorrowerPortalAccountCreated:
    """Provision a portal login for a borrower."""
    portal, account = provision_portal_account(db, current_user, borrower_id, payload)
    return BorrowerPortalAccountCreated(
        borrower_id=portal.borrower_id,
        user_account_id=account.id,
        email=account.email,
        status=account.status,
        created_at=portal.created_at,
    )
