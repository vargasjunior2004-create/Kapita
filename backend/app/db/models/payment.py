"""Payments, allocations, excess resolutions and reversals."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, TimestampMixin, UUIDMixin
from app.db.models.enums import (
    AllocationStatus,
    ExcessResolutionType,
    PaymentStatus,
    ReversalStatus,
)


class Payment(Base, UUIDMixin, TimestampMixin):
    """Immutable payment record. Corrections are made through reversals."""

    __tablename__ = "payments"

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
    borrower_id: Mapped[UUID] = mapped_column(
        ForeignKey("borrowers.id"),
        nullable=False,
        index=True,
    )
    registered_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    amount_received: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payment_method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="EFECTIVO",
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(PaymentStatus, native_enum=False, length=50),
        nullable=False,
        default=PaymentStatus.REGISTRADO,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_payments_lender_loan_received", "lender_id", "loan_id", "received_at"),
        UniqueConstraint(
            "lender_id",
            "idempotency_key",
            name="uq_payments_lender_idempotency_key",
        ),
        CheckConstraint("amount_received > 0", name="ck_payments_amount_positive"),
    )


class PaymentAllocation(Base, UUIDMixin):
    """Distribution of a payment across one installment."""

    __tablename__ = "payment_allocations"

    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    installment_id: Mapped[UUID] = mapped_column(
        ForeignKey("installments.id"),
        nullable=False,
        index=True,
    )
    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    amount_total: Mapped[Decimal] = mapped_column(Money, nullable=False)
    principal_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    interest_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    status: Mapped[AllocationStatus] = mapped_column(
        SAEnum(AllocationStatus, native_enum=False, length=50),
        nullable=False,
        default=AllocationStatus.VIGENTE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_payment_allocations_installment_status", "installment_id", "status"),
        CheckConstraint("amount_total > 0", name="ck_payment_allocations_amount_positive"),
        CheckConstraint("principal_amount >= 0", name="ck_payment_allocations_principal"),
        CheckConstraint("interest_amount >= 0", name="ck_payment_allocations_interest"),
        CheckConstraint(
            "amount_total = principal_amount + interest_amount",
            name="ck_payment_allocations_total",
        ),
    )


class PaymentExcessResolution(Base, UUIDMixin):
    """Explicit confirmation for an excess payment amount."""

    __tablename__ = "payment_excess_resolutions"

    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    excess_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    resolution_type: Mapped[ExcessResolutionType] = mapped_column(
        SAEnum(ExcessResolutionType, native_enum=False, length=50),
        nullable=False,
    )
    confirmed_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    confirmation_source: Mapped[str] = mapped_column(String(255), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (CheckConstraint("excess_amount > 0", name="ck_excess_amount_positive"),)


class PaymentReversal(Base, UUIDMixin):
    """Audited request/approval/application of a payment reversal."""

    __tablename__ = "payment_reversals"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id"),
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
    amount_reversed: Mapped[Decimal] = mapped_column(Money, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ReversalStatus] = mapped_column(
        SAEnum(ReversalStatus, native_enum=False, length=50),
        nullable=False,
        default=ReversalStatus.SOLICITADA,
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (CheckConstraint("amount_reversed > 0", name="ck_reversals_amount_positive"),)


class ReversalAllocation(Base, UUIDMixin):
    """Inverse movement tied to the original payment allocation."""

    __tablename__ = "reversal_allocations"

    reversal_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_reversals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_allocations.id"),
        nullable=False,
        index=True,
    )
    amount_total_reversed: Mapped[Decimal] = mapped_column(Money, nullable=False)
    principal_reversed: Mapped[Decimal] = mapped_column(Money, nullable=False)
    interest_reversed: Mapped[Decimal] = mapped_column(Money, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "reversal_id",
            "payment_allocation_id",
            name="uq_reversal_allocations",
        ),
        CheckConstraint(
            "amount_total_reversed > 0",
            name="ck_reversal_allocations_amount_positive",
        ),
        CheckConstraint("principal_reversed >= 0", name="ck_reversal_allocations_principal"),
        CheckConstraint("interest_reversed >= 0", name="ck_reversal_allocations_interest"),
        CheckConstraint(
            "amount_total_reversed = principal_reversed + interest_reversed",
            name="ck_reversal_allocations_total",
        ),
    )
