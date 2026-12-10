"""Borrowers, portal accounts and credit balance."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, TimestampMixin, UUIDMixin
from app.db.models.enums import BorrowerStatus, CreditTransactionType


class Borrower(Base, UUIDMixin, TimestampMixin):
    """Borrower owned by a lender."""

    __tablename__ = "borrowers"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[BorrowerStatus] = mapped_column(
        SAEnum(BorrowerStatus, native_enum=False, length=50),
        nullable=False,
        default=BorrowerStatus.ACTIVE,
    )

    __table_args__ = (
        Index(
            "ix_borrowers_lender_document",
            "lender_id",
            "document_number",
            unique=True,
        ),
    )


class BorrowerPortalAccount(Base, UUIDMixin, TimestampMixin):
    """Links a borrower to a login account for the borrower portal."""

    __tablename__ = "borrower_portal_accounts"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    borrower_id: Mapped[UUID] = mapped_column(
        ForeignKey("borrowers.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    user_account_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )


class BorrowerCreditBalance(Base, UUIDMixin, TimestampMixin):
    """Current credit balance derived from recorded transactions."""

    __tablename__ = "borrower_credit_balances"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    borrower_id: Mapped[UUID] = mapped_column(
        ForeignKey("borrowers.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BOB")
    available_balance: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )

    __table_args__ = (
        CheckConstraint("available_balance >= 0", name="ck_credit_balance_non_negative"),
    )


class BorrowerCreditTransaction(Base, UUIDMixin):
    """Immutable credit balance movement."""

    __tablename__ = "borrower_credit_transactions"

    credit_balance_id: Mapped[UUID] = mapped_column(
        ForeignKey("borrower_credit_balances.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    type: Mapped[CreditTransactionType] = mapped_column(
        SAEnum(CreditTransactionType, native_enum=False, length=50),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payments.id"),
        nullable=True,
    )
    installment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("installments.id"),
        nullable=True,
    )
    allocation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payment_allocations.id"),
        nullable=True,
    )
    reversal_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payment_reversals.id"),
        nullable=True,
    )
    related_credit_transaction_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("borrower_credit_transactions.id"),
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
    responsible_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        Index(
            "ix_credit_transactions_balance_occurred",
            "credit_balance_id",
            "occurred_at",
        ),
        CheckConstraint("amount > 0", name="ck_credit_transactions_amount_positive"),
        CheckConstraint("principal_amount >= 0", name="ck_credit_transactions_principal"),
        CheckConstraint("interest_amount >= 0", name="ck_credit_transactions_interest"),
        CheckConstraint(
            "amount = principal_amount + interest_amount OR "
            "(principal_amount = 0 AND interest_amount = 0)",
            name="ck_credit_transactions_components",
        ),
    )
