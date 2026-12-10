"""Operational dashboard response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ReportMetric = Literal["active", "overdue", "today", "cash", "condoned"]


class ReportDetailRequest(BaseModel):
    metric: ReportMetric
    start_date: date
    end_date: date
    as_of: date


class LoanDetailItem(BaseModel):
    kind: Literal["loan"] = "loan"
    borrower_name: str
    loan_id: UUID
    disbursement_date: date | None
    principal_balance: Decimal
    interest_balance: Decimal
    total_balance: Decimal
    loan_status: str


class InstallmentDetailItem(BaseModel):
    kind: Literal["installment"] = "installment"
    borrower_name: str
    borrower_id: UUID
    loan_id: UUID
    installment_number: int
    due_date: date
    scheduled_amount: Decimal
    paid_amount: Decimal
    balance: Decimal
    status: str
    days_overdue: int
    borrower_overdue_total: Decimal | None


class DetailAllocation(BaseModel):
    installment_number: int
    amount: Decimal


class CashDetailItem(BaseModel):
    kind: Literal["payment", "reversal"]
    borrower_name: str
    loan_id: UUID
    payment_id: UUID
    payment_received_at: datetime
    amount_received: Decimal
    event_at: datetime
    contribution: Decimal
    registered_by: str
    allocations: list[DetailAllocation]
    unapplied_amount: Decimal
    reversal_reason: str | None = None


class CondonationDetailItem(BaseModel):
    kind: Literal["condonation"] = "condonation"
    borrower_name: str
    loan_id: UUID
    installment_number: int
    amount: Decimal
    applied_at: datetime
    applied_by: str | None
    reason: str | None


ReportDetailItem = Annotated[
    LoanDetailItem | InstallmentDetailItem | CashDetailItem | CondonationDetailItem,
    Field(discriminator="kind"),
]


class ReportDetailPage(BaseModel):
    snapshot_id: UUID
    metric: ReportMetric
    as_of: date
    period_start: date
    period_end: date
    captured_at: datetime
    expires_at: datetime
    total_amount: Decimal
    total_count: int
    page: int
    page_size: int
    items: list[ReportDetailItem]


class OperationsDashboard(BaseModel):
    """Tenant-scoped portfolio, collection and condonation metrics."""

    currency: Literal["BOB"] = "BOB"
    timezone: Literal["America/La_Paz"] = "America/La_Paz"
    as_of: date
    period_start: date
    period_end: date
    active_loan_count: int
    active_portfolio_balance: Decimal
    overdue_installment_count: int
    overdue_balance: Decimal
    due_today_installment_count: int
    due_today_balance: Decimal
    cash_received_period: Decimal
    condoned_amount_period: Decimal


ExportReportType = Literal[
    "portfolio", "loans", "installments", "cash", "overdue", "borrowers", "condonations"
]


class ExportReportRequest(BaseModel):
    report_type: ExportReportType
    start_date: date
    end_date: date
    as_of: date
    loan_id: UUID | None = None
    status: str | None = Field(default=None, max_length=50)


class ExportReportPage(BaseModel):
    snapshot_id: UUID
    report_type: ExportReportType
    title: str
    filters: ExportReportRequest
    captured_at: datetime
    expires_at: datetime
    total_amount: Decimal | None
    total_count: int
    columns: list[str]
    items: list[list[str]]
    page: int
    page_size: int
