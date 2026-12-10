"""Collector assignment and daily collection queue schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr

from app.db.models.enums import CollectorAssignmentStatus, InstallmentStatus


class CollectorAssignmentCreate(BaseModel):
    """Assign one active collector to a loan."""

    collector_user_id: UUID


class CollectorAssignmentSummary(BaseModel):
    """Assignment record, including inactive history."""

    id: UUID
    loan_id: UUID
    lender_id: UUID
    collector_user_id: UUID
    collector_name: str | None
    collector_email: EmailStr
    assigned_by_user_id: UUID
    status: CollectorAssignmentStatus
    assigned_at: datetime
    unassigned_at: datetime | None


class CollectionQueueItem(BaseModel):
    """One unpaid installment currently due or overdue."""

    loan_id: UUID
    borrower_id: UUID
    borrower_name: str
    installment_id: UUID
    installment_number: int
    scheduled_due_date: date
    adjusted_due_date: date | None
    effective_due_date: date
    bucket: Literal["today", "overdue"]
    status: InstallmentStatus
    principal_balance: Decimal
    interest_balance: Decimal
    total_balance: Decimal


CollectionQueueBucket = Literal["today", "overdue", "all"]


class CollectionQueueResponse(BaseModel):
    """Collection queue and the date used to calculate its buckets."""

    as_of: date
    bucket: CollectionQueueBucket
    items: list[CollectionQueueItem]
