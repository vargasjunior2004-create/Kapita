"""Collector management and personal dashboard responses."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.cash_settlements import CashSettlementSummary


class CollectorSummary(BaseModel):
    id: UUID
    full_name: str | None
    email: str
    status: str
    assigned_loans: int
    borrowers_attended: int
    collected_amount: Decimal
    last_settlement_date: date | None
    last_settlement_status: str | None


class CollectorPage(BaseModel):
    items: list[CollectorSummary]
    total: int
    page: int
    page_size: int


class CollectorLoan(BaseModel):
    id: UUID
    borrower_id: UUID
    borrower_name: str
    loan_status: str
    assignment_id: UUID | None


class CollectorLoanPage(BaseModel):
    items: list[CollectorLoan]
    total: int
    page: int
    page_size: int


class CollectorPayment(BaseModel):
    id: UUID
    loan_id: UUID
    borrower_name: str
    received_at: datetime
    amount_received: Decimal
    net_amount: Decimal
    payment_method: str
    status: str


class CollectorPaymentPage(BaseModel):
    items: list[CollectorPayment]
    total: int
    page: int
    page_size: int


class CollectorAttendedBorrower(BaseModel):
    borrower_id: UUID
    borrower_name: str
    payment_count: int
    collected_amount: Decimal


class CollectorAttendedBorrowerPage(BaseModel):
    items: list[CollectorAttendedBorrower]
    total: int
    page: int
    page_size: int


class CollectorDashboard(BaseModel):
    start_date: date
    end_date: date
    payment_count: int
    collected_amount: Decimal
    borrowers_attended: int
    cash_pending: Decimal | None
    cash_issue: str | None
    last_settlement: CashSettlementSummary | None
    current_settlement_status: str | None
