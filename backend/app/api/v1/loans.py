"""Loan formalization, schedule and frequency-change endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi import status as http_status

from app.api.deps import DbSession, LenderOwner, LoanReader
from app.db.models.enums import LoanStatus
from app.schemas.loans import (
    LoanCreate,
    LoanDetail,
    LoanFrequencyChange,
    LoanPage,
    LoanSummary,
    ScheduleVersionSummary,
)
from app.services.loans import (
    change_frequency,
    create_loan,
    current_schedule,
    get_loan_for_read,
    list_loans,
    list_loans_page,
    loan_detail,
)

router = APIRouter(prefix="/loans", tags=["loans"])


@router.get("", response_model=list[LoanSummary])
def get_loans(
    current_user: LoanReader,
    db: DbSession,
    borrower_id: UUID | None = None,
    status_filter: Annotated[LoanStatus | None, Query(alias="status")] = None,
) -> list[LoanSummary]:
    """List loans visible to an owner, assigned collector or borrower."""
    return list_loans(
        db,
        current_user,
        borrower_id=borrower_id,
        loan_status=status_filter,
    )


@router.get("/page", response_model=LoanPage)
def get_loans_page(
    current_user: LoanReader,
    db: DbSession,
    borrower_id: UUID | None = None,
    status_filter: Annotated[LoanStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=255)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> LoanPage:
    """List visible loans with server-side pagination and filters."""
    return list_loans_page(
        db,
        current_user,
        borrower_id=borrower_id,
        loan_status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=LoanDetail, status_code=http_status.HTTP_201_CREATED)
def post_loan(
    payload: LoanCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> LoanDetail:
    """Formalize a loan and generate its first schedule version."""
    loan = create_loan(db, current_user, payload)
    return loan_detail(db, loan)


@router.get("/{loan_id}", response_model=LoanDetail)
def get_loan(
    loan_id: UUID,
    current_user: LoanReader,
    db: DbSession,
) -> LoanDetail:
    """Return a loan with its original terms and current schedule."""
    loan = get_loan_for_read(db, current_user, loan_id)
    return loan_detail(db, loan)


@router.get("/{loan_id}/schedule", response_model=ScheduleVersionSummary)
def get_loan_schedule(
    loan_id: UUID,
    current_user: LoanReader,
    db: DbSession,
) -> ScheduleVersionSummary:
    """Return the current schedule version of a loan."""
    loan = get_loan_for_read(db, current_user, loan_id)
    return current_schedule(db, loan)


@router.post("/{loan_id}/frequency-change", response_model=LoanDetail)
def post_loan_frequency_change(
    loan_id: UUID,
    payload: LoanFrequencyChange,
    current_user: LenderOwner,
    db: DbSession,
) -> LoanDetail:
    """Create a new schedule version for a pending loan."""
    loan = change_frequency(db, current_user, loan_id, payload)
    return loan_detail(db, loan)
