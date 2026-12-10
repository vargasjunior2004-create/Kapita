"""Debt condonations (partial or total)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, UUIDMixin
from app.db.models.enums import CondonationStatus


class Condonation(Base, UUIDMixin):
    """Independent movement that reduces debt without being a payment."""

    __tablename__ = "condonations"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    loan_id: Mapped[UUID] = mapped_column(
        ForeignKey("loans.id"),
        nullable=False,
        index=True,
    )
    installment_id: Mapped[UUID] = mapped_column(
        ForeignKey("installments.id"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    authorized_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=True,
    )
    principal_amount: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    interest_amount: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    total_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[CondonationStatus] = mapped_column(
        SAEnum(CondonationStatus, native_enum=False, length=50),
        nullable=False,
        default=CondonationStatus.SOLICITADA,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_condonations_lender_loan", "lender_id", "loan_id"),
        CheckConstraint("principal_amount >= 0", name="ck_condonations_principal"),
        CheckConstraint("interest_amount >= 0", name="ck_condonations_interest"),
        CheckConstraint(
            "total_amount = principal_amount + interest_amount",
            name="ck_condonations_total",
        ),
        CheckConstraint("total_amount > 0", name="ck_condonations_positive"),
    )
