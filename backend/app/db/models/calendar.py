"""Lender calendar exceptions and holidays."""

from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Index, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.db.models.enums import (
    CalendarExceptionAction,
    CalendarExceptionScope,
    CalendarExceptionType,
)


class CalendarException(Base, UUIDMixin, TimestampMixin):
    """Date-level exception. lender_id = NULL means platform-wide reference."""

    __tablename__ = "calendar_exceptions"

    lender_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=True,
        index=True,
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[CalendarExceptionType] = mapped_column(
        SAEnum(CalendarExceptionType, native_enum=False, length=50),
        nullable=False,
    )
    scope: Mapped[CalendarExceptionScope] = mapped_column(
        SAEnum(CalendarExceptionScope, native_enum=False, length=50),
        nullable=False,
    )
    action: Mapped[CalendarExceptionAction] = mapped_column(
        SAEnum(CalendarExceptionAction, native_enum=False, length=50),
        nullable=False,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_calendar_exceptions_lender_date", "lender_id", "date"),
    )
