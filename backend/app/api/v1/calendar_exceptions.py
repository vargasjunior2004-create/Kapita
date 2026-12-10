"""Lender calendar exception endpoints."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import DbSession, LenderOwner
from app.schemas.calendar import CalendarExceptionCreate, CalendarExceptionSummary
from app.services.calendar import (
    create_exception,
    delete_exception,
    list_exceptions,
)

router = APIRouter(prefix="/calendar-exceptions", tags=["calendar"])


@router.get("", response_model=list[CalendarExceptionSummary])
def get_calendar_exceptions(
    current_user: LenderOwner,
    db: DbSession,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
) -> list[CalendarExceptionSummary]:
    """List global and lender-specific calendar exceptions."""
    rows = list_exceptions(db, current_user, from_date=from_date, to_date=to_date)
    return [CalendarExceptionSummary.model_validate(row) for row in rows]


@router.post(
    "",
    response_model=CalendarExceptionSummary,
    status_code=status.HTTP_201_CREATED,
)
def post_calendar_exception(
    payload: CalendarExceptionCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> CalendarExceptionSummary:
    """Create a lender-scoped calendar exception."""
    exception = create_exception(db, current_user, payload)
    return CalendarExceptionSummary.model_validate(exception)


@router.delete("/{exception_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_calendar_exception(
    exception_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
) -> Response:
    """Delete a lender-scoped calendar exception."""
    delete_exception(db, current_user, exception_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
