"""Collector assignments by loan."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.db.models.enums import CollectorAssignmentStatus


class CollectorAssignment(Base, UUIDMixin, TimestampMixin):
    """Assigns a collector to a loan. Historical rows are kept."""

    __tablename__ = "collector_assignments"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    loan_id: Mapped[UUID] = mapped_column(
        ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    collector_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
        index=True,
    )
    assigned_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    status: Mapped[CollectorAssignmentStatus] = mapped_column(
        SAEnum(CollectorAssignmentStatus, native_enum=False, length=50),
        nullable=False,
        default=CollectorAssignmentStatus.ACTIVE,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    unassigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_collector_assignments_collector_status", "collector_user_id", "status"),
        Index("ix_collector_assignments_loan_status", "loan_id", "status"),
        Index(
            "uq_collector_assignments_active_loan_collector",
            "loan_id",
            "collector_user_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )
