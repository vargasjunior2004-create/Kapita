"""Cash settlement requests and responses."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.services.cash_reconciliation import PaymentMedium


class CashPaymentReviewItem(BaseModel):
    version: int
    medium: PaymentMedium
    verified_cash_received: Decimal | None
    reason: str
    reviewed_by_user_id: UUID
    reviewer_name: str
    created_at: datetime


class CashPaymentItem(BaseModel):
    payment_id: UUID
    loan_id: UUID
    borrower_name: str
    received_at: datetime
    amount_received: Decimal
    payment_method: str
    medium: PaymentMedium | None
    cash_amount: Decimal | None
    accounting_amount: Decimal | None
    issue: str | None
    reviews: list[CashPaymentReviewItem] = Field(default_factory=list)


class CashPreview(BaseModel):
    cutoff_date: date
    expected_amount: Decimal | None
    accounting_cash: Decimal | None
    accounting_electronic: Decimal | None
    cash_payment_count: int
    payments: list[CashPaymentItem]
    total: int
    page: int
    page_size: int


class CashReviewCreate(BaseModel):
    medium: PaymentMedium
    verified_cash_received: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    reason: str = Field(min_length=2, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("El motivo es obligatorio.")
        return value


class CashSettlementCreate(BaseModel):
    request_id: UUID
    delivered_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    observation: str | None = Field(default=None, max_length=1000)
    shortfall_justification: str | None = Field(default=None, max_length=1000)


class CashResubmission(BaseModel):
    shortfall_justification: str | None = Field(default=None, max_length=1000)


class CashDeliveryCreate(BaseModel):
    request_id: UUID
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class CashObservation(BaseModel):
    observation: str = Field(min_length=2, max_length=1000)

    @field_validator("observation")
    @classmethod
    def clean_observation(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("La observación es obligatoria.")
        return value


class CashDeliveryItem(BaseModel):
    id: UUID
    amount: Decimal
    registered_by_user_id: UUID
    registered_by_name: str
    created_at: datetime


class CashSettlementSummary(BaseModel):
    id: UUID
    collector_user_id: UUID
    collector_name: str
    settlement_date: date
    expected_amount: Decimal
    delivered_amount: Decimal
    difference: Decimal
    status: Literal["SUBMITTED", "OBSERVED", "CONFIRMED"]
    observation: str | None
    shortfall_justification: str | None
    confirmed_by_user_id: UUID | None
    confirmed_at: datetime | None
    created_at: datetime
    payment_count: int
    reversal_incidents: int


class CashSettlementDetail(CashSettlementSummary):
    confirmed_by_name: str | None
    payments: list[CashPaymentItem]
    payments_page: int
    payments_page_size: int
    deliveries: list[CashDeliveryItem]


class CashSettlementPage(BaseModel):
    items: list[CashSettlementSummary]
    total: int
    page: int
    page_size: int
