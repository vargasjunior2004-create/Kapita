"""Payment, credit, reversal and condonation API schemas."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models.enums import (
    CondonationStatus,
    ExcessConfirmationSource,
    ExcessResolutionType,
    InstallmentStatus,
    LoanStatus,
    PaymentStatus,
    ReversalStatus,
)


class PaymentCreate(BaseModel):
    """Register money received for a selected installment."""

    installment_id: UUID
    amount_received: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_method: str = Field(default="EFECTIVO", min_length=1, max_length=50)
    received_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=100)
    excess_resolution: ExcessResolutionType | None = None
    confirmation_source: ExcessConfirmationSource | None = None

    @field_validator("payment_method")
    @classmethod
    def clean_payment_method(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El método de pago es obligatorio.")
        return cleaned

    @field_validator("notes", "idempotency_key")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_excess_confirmation(self) -> "PaymentCreate":
        if self.excess_resolution is None and self.confirmation_source is not None:
            raise ValueError("La fuente de confirmación requiere una opción de excedente.")
        if self.excess_resolution is not None and self.confirmation_source is None:
            raise ValueError("La opción de excedente requiere confirmación explícita.")
        return self


class AllocationSummary(BaseModel):
    """A payment movement assigned to one installment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    installment_id: UUID
    amount_total: Decimal
    principal_amount: Decimal
    interest_amount: Decimal
    status: str


class ReversalSummary(BaseModel):
    """A requested or applied reversal."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    amount_reversed: Decimal
    reason: str
    status: ReversalStatus
    requested_by_user_id: UUID
    authorized_by_user_id: UUID | None
    requested_at: datetime
    authorized_at: datetime | None
    applied_at: datetime | None
    dependent_operations: bool = False


class ExcessResolutionSummary(BaseModel):
    """The recorded explicit decision for a payment excess."""

    model_config = ConfigDict(from_attributes=True)

    excess_amount: Decimal
    resolution_type: ExcessResolutionType
    confirmed_by_user_id: UUID
    confirmation_source: str
    confirmed_at: datetime
    notes: str | None


class PaymentSummary(BaseModel):
    """Payment history visible to the loan's authorized users."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    loan_id: UUID
    borrower_id: UUID
    amount_received: Decimal
    payment_method: str
    received_at: datetime
    status: PaymentStatus
    notes: str | None
    allocations: list[AllocationSummary] = Field(default_factory=list)
    reversals: list[ReversalSummary] = Field(default_factory=list)
    excess_resolution: ExcessResolutionSummary | None = None


class CondonationCreate(BaseModel):
    """Request or apply a capital/interest condonation."""

    installment_id: UUID
    principal_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    interest_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    reason: str = Field(min_length=2, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("El motivo es obligatorio.")
        return cleaned

    @model_validator(mode="after")
    def validate_amounts(self) -> "CondonationCreate":
        if self.principal_amount + self.interest_amount <= 0:
            raise ValueError("La condonación debe ser mayor a cero.")
        return self


class CondonationDecision(BaseModel):
    """Reason and decision for a pending condonation."""

    approved: bool
    reason: str | None = Field(default=None, max_length=1000)


class CondonationSummary(BaseModel):
    """Condonation state and affected amounts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    loan_id: UUID
    installment_id: UUID
    principal_amount: Decimal
    interest_amount: Decimal
    total_amount: Decimal
    reason: str
    status: CondonationStatus
    requested_by_user_id: UUID
    authorized_by_user_id: UUID | None
    created_at: datetime


class ReversalCreate(BaseModel):
    """Request a partial or total payment reversal."""

    amount_reversed: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=2, max_length=1000)
    reviewed_dependents: bool = False

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("El motivo es obligatorio.")
        return cleaned


class ReversalDecision(BaseModel):
    """Owner approval or rejection, including dependent-operation review."""

    approved: bool
    reviewed_dependents: bool = False
    reason: str | None = Field(default=None, max_length=1000)


class CreditBalanceSummary(BaseModel):
    """Current borrower credit balance."""

    borrower_id: UUID
    currency: str
    available_balance: Decimal


class CreditApplicationCreate(BaseModel):
    """Apply confirmed borrower credit to the selected and later installments."""

    loan_id: UUID
    installment_id: UUID
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    confirmation_source: ExcessConfirmationSource


class CreditApplicationSummary(BaseModel):
    """Result of applying a credit balance to installments."""

    loan_id: UUID
    applied_amount: Decimal
    available_balance: Decimal
    installment_status: InstallmentStatus
    loan_status: LoanStatus
