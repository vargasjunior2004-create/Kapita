"""Lender calendar resolution used by schedule generation."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.calendar import CalendarException
from app.db.models.enums import (
    CalendarExceptionAction,
    CalendarExceptionScope,
)
from app.schemas.calendar import CalendarExceptionCreate
from app.services.audit import record_event


@dataclass(frozen=True, slots=True)
class DatabaseCalendar:
    """Enabled/disabled day rules loaded from the tenant calendar."""

    rules: Mapping[date, bool]

    def is_enabled(self, day: date) -> bool:
        """Return whether the date is enabled; unlisted days are enabled."""
        return self.rules.get(day, True)


def load_calendar(db: Session, lender_id: UUID) -> DatabaseCalendar:
    """Load global and lender-specific exceptions for schedule generation.

    Global rules are applied first and lender-specific rules override them.
    Calendar exceptions never rewrite a formalized schedule automatically; they
    only affect schedules generated after the exception is recorded.
    """
    rows = db.execute(
        select(
            CalendarException.date,
            CalendarException.action,
            CalendarException.lender_id,
            CalendarException.created_at,
        ).where(
            (CalendarException.lender_id == lender_id)
            | (CalendarException.lender_id.is_(None))
        )
    ).all()

    rules: dict[date, bool] = {}
    for row_date, action, _row_lender_id, _created_at in sorted(
        rows,
        key=lambda row: (row[2] is not None, row[3]),
    ):
        rules[row_date] = action == CalendarExceptionAction.HABILITAR

    return DatabaseCalendar(rules=rules)


def _require_owner(actor: CurrentUser) -> UUID:
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede gestionar el calendario.",
        )
    return actor.lender_id


def list_exceptions(
    db: Session,
    actor: CurrentUser,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[CalendarException]:
    """List global and lender-specific exceptions visible to the owner."""
    lender_id = _require_owner(actor)
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha inicial no puede ser posterior a la fecha final.",
        )

    statement = select(CalendarException).where(
        (CalendarException.lender_id == lender_id)
        | (CalendarException.lender_id.is_(None))
    )
    if from_date is not None:
        statement = statement.where(CalendarException.date >= from_date)
    if to_date is not None:
        statement = statement.where(CalendarException.date <= to_date)
    return list(
        db.scalars(
            statement.order_by(CalendarException.date, CalendarException.created_at)
        ).all()
    )


def create_exception(
    db: Session,
    actor: CurrentUser,
    payload: CalendarExceptionCreate,
) -> CalendarException:
    """Create a lender-scoped exception and audit the configuration change."""
    lender_id = _require_owner(actor)
    duplicate = db.scalar(
        select(CalendarException.id).where(
            CalendarException.lender_id == lender_id,
            CalendarException.date == payload.date,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una excepción para esa fecha en la organización.",
        )

    exception = CalendarException(
        lender_id=lender_id,
        date=payload.date,
        description=payload.description,
        type=payload.type,
        scope=CalendarExceptionScope.LENDER,
        action=payload.action,
        created_by_user_id=actor.user_id,
    )
    db.add(exception)
    db.flush()
    record_event(
        db,
        action="CALENDAR_EXCEPTION_CREATED",
        entity_type="calendar_exception",
        actor=actor,
        lender_id=lender_id,
        entity_id=exception.id,
        after={
            "date": exception.date.isoformat(),
            "description": exception.description,
            "type": exception.type.value,
            "action": exception.action.value,
        },
    )
    db.commit()
    db.refresh(exception)
    return exception


def delete_exception(
    db: Session,
    actor: CurrentUser,
    exception_id: UUID,
) -> None:
    """Delete a lender-scoped exception; global rules are read-only here."""
    lender_id = _require_owner(actor)
    exception = db.get(CalendarException, exception_id)
    if exception is None or exception.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Excepción de calendario no encontrada.",
        )

    record_event(
        db,
        action="CALENDAR_EXCEPTION_DELETED",
        entity_type="calendar_exception",
        actor=actor,
        lender_id=lender_id,
        entity_id=exception.id,
        before={
            "date": exception.date.isoformat(),
            "description": exception.description,
            "type": exception.type.value,
            "action": exception.action.value,
        },
    )
    db.delete(exception)
    db.commit()
