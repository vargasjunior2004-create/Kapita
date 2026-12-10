"""Collector management and personal activity endpoints."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import DbSession, LenderOwner, LenderStaff
from app.schemas.collectors import (
    CollectorAttendedBorrowerPage,
    CollectorDashboard,
    CollectorLoanPage,
    CollectorPage,
    CollectorPaymentPage,
)
from app.services import collectors

router = APIRouter(prefix="/collectors", tags=["collectors"])


@router.get("", response_model=CollectorPage)
def get_collectors(
    current_user: LenderOwner,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = Query(default=None, max_length=255),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CollectorPage:
    return collectors.list_collectors(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        search=search,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get("/me/dashboard", response_model=CollectorDashboard)
def get_dashboard(
    current_user: LenderStaff,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
) -> CollectorDashboard:
    return collectors.dashboard(db, current_user, start_date=start_date, end_date=end_date)


@router.get("/me/payments", response_model=CollectorPaymentPage)
def get_payments(
    current_user: LenderStaff,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    valid_only: bool = False,
) -> CollectorPaymentPage:
    return collectors.own_payments(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
        valid_only=valid_only,
    )


@router.get("/me/borrowers-attended", response_model=CollectorAttendedBorrowerPage)
def get_attended_borrowers(
    current_user: LenderStaff,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CollectorAttendedBorrowerPage:
    return collectors.attended_borrowers(
        db, current_user, start_date=start_date, end_date=end_date, page=page, page_size=page_size
    )


@router.get("/{collector_id}/loans", response_model=CollectorLoanPage)
def get_collector_loans(
    collector_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
    search: str | None = Query(default=None, max_length=255),
    assigned_only: bool = True,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CollectorLoanPage:
    return collectors.collector_loans(
        db,
        current_user,
        collector_id,
        search=search,
        assigned_only=assigned_only,
        page=page,
        page_size=page_size,
    )


@router.get("/{collector_id}/payments", response_model=CollectorPaymentPage)
def get_collector_payments(
    collector_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CollectorPaymentPage:
    return collectors.managed_payments(
        db,
        current_user,
        collector_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
