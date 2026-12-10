"""Short-lived, user-scoped dashboard detail snapshots."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, UUIDMixin


class ReportSnapshot(Base, UUIDMixin):
    __tablename__ = "report_snapshots"

    lender_id: Mapped[UUID] = mapped_column(ForeignKey("lenders.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), nullable=False)
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    filters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (Index("ix_report_snapshots_expires_at", "expires_at"),)


class ReportSnapshotItem(Base):
    __tablename__ = "report_snapshot_items"

    snapshot_id: Mapped[UUID] = mapped_column(
        ForeignKey("report_snapshots.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    loan_id: Mapped[UUID | None] = mapped_column(ForeignKey("loans.id"), nullable=True)
    borrower_id: Mapped[UUID | None] = mapped_column(ForeignKey("borrowers.id"), nullable=True)
    contribution: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
