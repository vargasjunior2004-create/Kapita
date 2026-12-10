"""Cash settlements and their immutable payment and delivery records."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, TimestampMixin, UUIDMixin


class CashSettlement(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "cash_settlements"

    lender_id: Mapped[UUID] = mapped_column(ForeignKey("lenders.id"), nullable=False)
    collector_user_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), nullable=False)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    initial_delivered_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    initial_observation: Mapped[str | None] = mapped_column(Text)
    initial_shortfall_justification: Mapped[str | None] = mapped_column(Text)
    shortfall_justification: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    observation: Mapped[str | None] = mapped_column(Text)
    confirmed_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("expected_amount >= 0", name="ck_cash_settlement_expected"),
        CheckConstraint(
            "initial_delivered_amount >= 0", name="ck_cash_settlement_initial_delivery"
        ),
        CheckConstraint(
            "status IN ('SUBMITTED', 'OBSERVED', 'CONFIRMED')",
            name="ck_cash_settlement_status",
        ),
        Index(
            "ix_cash_settlements_lender_collector_date",
            "lender_id",
            "collector_user_id",
            "settlement_date",
        ),
    )


class CashSettlementItem(Base, UUIDMixin):
    __tablename__ = "cash_settlement_items"

    settlement_id: Mapped[UUID] = mapped_column(ForeignKey("cash_settlements.id"), nullable=False)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"), nullable=False, unique=True)
    medium: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    accounting_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    reversal_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "expected_amount >= 0 AND accounting_amount >= 0", name="ck_cash_item_amounts"
        ),
        CheckConstraint("medium IN ('CASH', 'ELECTRONIC')", name="ck_cash_item_medium"),
        CheckConstraint(
            "medium = 'CASH' OR expected_amount = 0", name="ck_cash_item_electronic_no_cash"
        ),
        Index("ix_cash_settlement_items_settlement", "settlement_id"),
    )


class CashSettlementDelivery(Base, UUIDMixin):
    __tablename__ = "cash_settlement_deliveries"

    settlement_id: Mapped[UUID] = mapped_column(ForeignKey("cash_settlements.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    registered_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_cash_delivery_amount"),
        Index("ix_cash_deliveries_settlement", "settlement_id"),
    )


class CashPaymentReview(Base, UUIDMixin):
    """Owner's audit record for a method classification or reversal investigation."""

    __tablename__ = "cash_payment_reviews"

    lender_id: Mapped[UUID] = mapped_column(ForeignKey("lenders.id"), nullable=False)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    medium: Mapped[str] = mapped_column(String(20), nullable=False)
    verified_cash_received: Mapped[Decimal | None] = mapped_column(Money)
    reversal_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("medium IN ('CASH', 'ELECTRONIC')", name="ck_cash_review_medium"),
        UniqueConstraint("payment_id", "version", name="uq_cash_review_payment_version"),
        CheckConstraint(
            "verified_cash_received IS NULL OR verified_cash_received >= 0",
            name="ck_cash_review_received",
        ),
        Index("ix_cash_reviews_payment_created", "payment_id", "created_at"),
    )
