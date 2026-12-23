"""Loan formalization, schedule and frequency-change schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.db.models.enums import (
    FrequencyType,
    InstallmentStatus,
    LoanStatus,
    ScheduleVersionStatus,
)
from app.services.financial_engine import (
    MAX_TERM_COUNT,
    FinancialEngineError,
    normalize_frequency_config,
)


class _FrequencyPayload(BaseModel):
    """Shared frequency validation for loan creation and rescheduling."""

    frequency_type: FrequencyType
    frequency_config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_frequency(self) -> Self:
        try:
            self.frequency_config = normalize_frequency_config(
                self.frequency_type,
                self.frequency_config,
            )
        except FinancialEngineError as exc:
            raise ValueError(str(exc)) from exc
        return self


class LoanCreate(_FrequencyPayload):
    """Formalize a new FLAT_TOTAL_TERM loan."""

    borrower_id: UUID
    principal_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    total_rate_percent: Decimal = Field(ge=0, max_digits=7, decimal_places=4)
    term_count: int = Field(ge=1, le=MAX_TERM_COUNT)
    start_date: date
    disbursement_date: date | None = None


class LoanFrequencyChange(_FrequencyPayload):
    """Replace the current schedule with a new frequency version."""

    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("El motivo del cambio es obligatorio.")
        return cleaned


class InstallmentSummary(BaseModel):
    """One installment of a schedule version."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    installment_number: int
    scheduled_due_date: date
    adjusted_due_date: date | None
    adjustment_reason: str | None
    principal_scheduled: Decimal
    interest_scheduled: Decimal
    total_scheduled: Decimal
    principal_paid: Decimal
    interest_paid: Decimal
    principal_condoned: Decimal
    interest_condoned: Decimal
    principal_balance: Decimal
    interest_balance: Decimal
    total_balance: Decimal
    status: InstallmentStatus


class ScheduleVersionSummary(BaseModel):
    """A loan schedule version with its installments."""

    id: UUID
    version_number: int
    status: ScheduleVersionStatus
    frequency_type: FrequencyType
    frequency_config: dict[str, Any]
    reason: str | None
    created_at: datetime
    installments: list[InstallmentSummary]


class LoanSummary(BaseModel):
    """Safe loan representation for lists and the borrower portal."""

    id: UUID
    lender_id: UUID
    borrower_id: UUID
    borrower_name: str
    principal_amount: Decimal
    total_rate_percent: Decimal
    interest_total: Decimal
    total_payable: Decimal
    term_count: int
    frequency_type: FrequencyType
    frequency_config: dict[str, Any]
    start_date: date
    disbursement_date: date | None
    status: LoanStatus
    current_schedule_version_id: UUID | None
    formalized_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LoanDetail(LoanSummary):
    """Loan with its immutable snapshot and current schedule."""

    original_terms: dict[str, Any]
    schedule: ScheduleVersionSummary | None


class LoanPage(BaseModel):
    """Paginated list of loans visible to the current user."""

    items: list[LoanSummary]
    total: int
    page: int
    page_size: int
