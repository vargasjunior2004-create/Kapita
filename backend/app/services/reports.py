"""Tenant-scoped operational dashboard metrics."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.core.identity import CurrentUser
from app.db.models.audit import AuditEvent
from app.db.models.collection import CollectorAssignment
from app.db.models.condonation import Condonation
from app.db.models.enums import (
    CollectorAssignmentStatus,
    CondonationStatus,
    LoanStatus,
    ReversalStatus,
    RoleCode,
)
from app.db.models.loan import Installment, Loan, LoanScheduleVersion
from app.db.models.payment import Payment, PaymentReversal
from app.schemas.reports import OperationsDashboard

_BOLIVIA_TIMEZONE = ZoneInfo("America/La_Paz")
_ZERO = Decimal("0.00")


def _period_dates(
    start_date: date | None,
    end_date: date | None,
    as_of: date | None,
) -> tuple[date, date, date]:
    effective_as_of = as_of or datetime.now(_BOLIVIA_TIMEZONE).date()
    if start_date is None and end_date is None:
        return effective_as_of.replace(day=1), effective_as_of, effective_as_of
    if start_date is None or end_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Debe indicar ambas fechas del período.",
        )
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha inicial no puede ser posterior a la fecha final.",
        )
    return start_date, end_date, effective_as_of


def _utc_period_bounds(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    local_start = datetime.combine(start_date, time.min, tzinfo=_BOLIVIA_TIMEZONE)
    local_end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=_BOLIVIA_TIMEZONE)
    return local_start.astimezone(UTC), local_end.astimezone(UTC)


def visible_loan_ids(actor: CurrentUser) -> Select[UUID]:
    """Build the same tenant and assignment scope for every report."""
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar reportes financieros.",
        )
    if (
        not actor.is_lender_owner
        and not actor.is_lender_viewer
        and RoleCode.COLLECTOR not in actor.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar reportes financieros.",
        )
    visible = select(Loan.id).where(Loan.lender_id == lender_id)
    if not actor.is_lender_owner and not actor.is_lender_viewer:
        visible = visible.where(
            Loan.id.in_(
                select(CollectorAssignment.loan_id).where(
                    CollectorAssignment.lender_id == lender_id,
                    CollectorAssignment.collector_user_id == actor.user_id,
                    CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
                )
            )
        )
    return visible


def effective_installment_ids(loan_ids: Select[UUID]) -> Select[UUID]:
    """Select the latest version of each installment number for visible loans."""
    ranked = (
        select(
            Installment.id.label("id"),
            func.row_number()
            .over(
                partition_by=(Installment.loan_id, Installment.installment_number),
                order_by=LoanScheduleVersion.version_number.desc(),
            )
            .label("position"),
        )
        .join(LoanScheduleVersion, LoanScheduleVersion.id == Installment.schedule_version_id)
        .where(Installment.loan_id.in_(loan_ids))
        .subquery()
    )
    return select(ranked.c.id).where(ranked.c.position == 1)


def operations_dashboard(
    db: Session,
    actor: CurrentUser,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    as_of: date | None = None,
) -> OperationsDashboard:
    """Aggregate current portfolio and period movements for an owner or collector."""
    lender_id = actor.lender_id
    visible = visible_loan_ids(actor)
    assert lender_id is not None

    period_start, period_end, effective_as_of = _period_dates(start_date, end_date, as_of)
    period_start_utc, period_end_utc = _utc_period_bounds(period_start, period_end)
    active_loan_ids = select(Loan.id).where(
        Loan.lender_id == lender_id,
        Loan.status.in_([LoanStatus.ACTIVO, LoanStatus.ATRASADO]),
        Loan.id.in_(visible),
        Loan.current_schedule_version_id.is_not(None),
    )

    effective_due_date = func.coalesce(
        Installment.adjusted_due_date,
        Installment.scheduled_due_date,
    )
    installment_filter = (
        Installment.lender_id == lender_id,
        Installment.id.in_(effective_installment_ids(active_loan_ids)),
        Loan.id.in_(active_loan_ids),
        Installment.total_balance > 0,
    )
    aggregate = db.execute(
        select(
            func.count(func.distinct(Loan.id)),
            func.coalesce(func.sum(Installment.total_balance), _ZERO),
            func.count(
                case(
                    (effective_due_date < effective_as_of, Installment.id),
                )
            ),
            func.coalesce(
                func.sum(
                    case(
                        (effective_due_date < effective_as_of, Installment.total_balance),
                        else_=_ZERO,
                    )
                ),
                _ZERO,
            ),
            func.count(
                case(
                    (effective_due_date == effective_as_of, Installment.id),
                )
            ),
            func.coalesce(
                func.sum(
                    case(
                        (effective_due_date == effective_as_of, Installment.total_balance),
                        else_=_ZERO,
                    )
                ),
                _ZERO,
            ),
        )
        .select_from(Installment)
        .join(Loan, Loan.id == Installment.loan_id)
        .where(*installment_filter)
    ).one()

    cash_received = (
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_received), _ZERO)).where(
                Payment.lender_id == lender_id,
                Payment.loan_id.in_(visible),
                Payment.received_at >= period_start_utc,
                Payment.received_at < period_end_utc,
            )
        )
        or _ZERO
    )
    applied_reversals = (
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_reversed), _ZERO))
            .join(Payment, Payment.id == PaymentReversal.payment_id)
            .where(
                PaymentReversal.lender_id == lender_id,
                PaymentReversal.status == ReversalStatus.APLICADA,
                PaymentReversal.applied_at >= period_start_utc,
                PaymentReversal.applied_at < period_end_utc,
                Payment.loan_id.in_(visible),
            )
        )
        or _ZERO
    )
    condoned_amount = (
        db.scalar(
            select(func.coalesce(func.sum(Condonation.total_amount), _ZERO))
            .join(
                AuditEvent,
                AuditEvent.entity_id == Condonation.id,
            )
            .where(
                Condonation.lender_id == lender_id,
                Condonation.loan_id.in_(visible),
                Condonation.status == CondonationStatus.APLICADA,
                AuditEvent.lender_id == lender_id,
                AuditEvent.action == "CONDONATION_APPLIED",
                AuditEvent.entity_type == "condonation",
                AuditEvent.created_at >= period_start_utc,
                AuditEvent.created_at < period_end_utc,
            )
        )
        or _ZERO
    )

    return OperationsDashboard(
        as_of=effective_as_of,
        period_start=period_start,
        period_end=period_end,
        active_loan_count=aggregate[0],
        active_portfolio_balance=aggregate[1],
        overdue_installment_count=aggregate[2],
        overdue_balance=aggregate[3],
        due_today_installment_count=aggregate[4],
        due_today_balance=aggregate[5],
        cash_received_period=cash_received - applied_reversals,
        condoned_amount_period=condoned_amount,
    )
