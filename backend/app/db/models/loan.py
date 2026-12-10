"""Loans, original terms, schedule versions and installments."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Money, TimestampMixin, UUIDMixin
from app.db.models.enums import (
    FrequencyType,
    InstallmentStatus,
    LoanStatus,
    ScheduleVersionStatus,
)


class Loan(Base, UUIDMixin, TimestampMixin):
    """Formalized loan with immutable original terms."""

    __tablename__ = "loans"

    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    borrower_id: Mapped[UUID] = mapped_column(
        ForeignKey("borrowers.id"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=False,
    )
    principal_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(7, 4),
        nullable=False,
    )
    interest_total: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_payable: Mapped[Decimal] = mapped_column(Money, nullable=False)
    term_count: Mapped[int] = mapped_column(Integer, nullable=False)
    frequency_type: Mapped[FrequencyType] = mapped_column(
        SAEnum(FrequencyType, native_enum=False, length=50),
        nullable=False,
    )
    frequency_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    disbursement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[LoanStatus] = mapped_column(
        SAEnum(LoanStatus, native_enum=False, length=50),
        nullable=False,
        default=LoanStatus.ACTIVO,
    )
    current_schedule_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "loan_schedule_versions.id",
            use_alter=True,
            name="fk_loans_current_schedule_version",
        ),
        nullable=True,
    )
    formalized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_loans_lender_borrower_status", "lender_id", "borrower_id", "status"),
        CheckConstraint("principal_amount > 0", name="ck_loans_principal_positive"),
        CheckConstraint("total_rate_percent >= 0", name="ck_loans_rate_non_negative"),
        CheckConstraint("interest_total >= 0", name="ck_loans_interest_non_negative"),
        CheckConstraint("term_count > 0", name="ck_loans_term_positive"),
        CheckConstraint(
            "total_payable = principal_amount + interest_total",
            name="ck_loans_total_payable",
        ),
    )


class LoanOriginalTerms(Base, UUIDMixin):
    """Immutable snapshot of the terms at formalization time."""

    __tablename__ = "loan_original_terms"

    loan_id: Mapped[UUID] = mapped_column(
        ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class LoanScheduleVersion(Base, UUIDMixin):
    """Versioned schedule. Previous versions are kept as HISTORICO."""

    __tablename__ = "loan_schedule_versions"

    loan_id: Mapped[UUID] = mapped_column(
        ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ScheduleVersionStatus] = mapped_column(
        SAEnum(ScheduleVersionStatus, native_enum=False, length=50),
        nullable=False,
    )
    frequency_type: Mapped[FrequencyType] = mapped_column(
        SAEnum(FrequencyType, native_enum=False, length=50),
        nullable=False,
    )
    frequency_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    authorized_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_accounts.id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "loan_id",
            "version_number",
            name="uq_loan_schedule_versions_loan_version",
        ),
    )


class Installment(Base, UUIDMixin, TimestampMixin):
    """Scheduled installment with original and adjusted due dates."""

    __tablename__ = "installments"

    loan_id: Mapped[UUID] = mapped_column(
        ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    schedule_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("loan_schedule_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lender_id: Mapped[UUID] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=False,
        index=True,
    )
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduled_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    adjusted_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    adjustment_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    principal_scheduled: Mapped[Decimal] = mapped_column(Money, nullable=False)
    interest_scheduled: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_scheduled: Mapped[Decimal] = mapped_column(Money, nullable=False)
    principal_paid: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    interest_paid: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    principal_condoned: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    interest_condoned: Mapped[Decimal] = mapped_column(
        Money,
        nullable=False,
        default=Decimal("0.00"),
    )
    principal_balance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    interest_balance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_balance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    status: Mapped[InstallmentStatus] = mapped_column(
        SAEnum(InstallmentStatus, native_enum=False, length=50),
        nullable=False,
        default=InstallmentStatus.PENDIENTE,
    )

    __table_args__ = (
        UniqueConstraint(
            "schedule_version_id",
            "installment_number",
            name="uq_installments_version_number",
        ),
        Index(
            "ix_installments_loan_version_number",
            "loan_id",
            "schedule_version_id",
            "installment_number",
        ),
        Index(
            "ix_installments_lender_due_status",
            "lender_id",
            "adjusted_due_date",
            "status",
        ),
        CheckConstraint("principal_scheduled >= 0", name="ck_installments_principal_sched"),
        CheckConstraint("interest_scheduled >= 0", name="ck_installments_interest_sched"),
        CheckConstraint(
            "total_scheduled = principal_scheduled + interest_scheduled",
            name="ck_installments_total_scheduled",
        ),
        CheckConstraint("principal_paid >= 0", name="ck_installments_principal_paid"),
        CheckConstraint("interest_paid >= 0", name="ck_installments_interest_paid"),
        CheckConstraint("principal_condoned >= 0", name="ck_installments_principal_condoned"),
        CheckConstraint("interest_condoned >= 0", name="ck_installments_interest_condoned"),
        CheckConstraint("principal_balance >= 0", name="ck_installments_principal_balance"),
        CheckConstraint("interest_balance >= 0", name="ck_installments_interest_balance"),
        CheckConstraint("total_balance >= 0", name="ck_installments_total_balance_non_neg"),
        CheckConstraint(
            "principal_paid + principal_condoned + principal_balance = principal_scheduled",
            name="ck_installments_principal_invariant",
        ),
        CheckConstraint(
            "interest_paid + interest_condoned + interest_balance = interest_scheduled",
            name="ck_installments_interest_invariant",
        ),
        CheckConstraint(
            "total_balance = principal_balance + interest_balance",
            name="ck_installments_total_balance",
        ),
    )
