"""Paginated, immutable snapshots of the records behind dashboard metrics."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, func, insert, literal, select, union_all
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.audit import AuditEvent
from app.db.models.borrower import Borrower
from app.db.models.condonation import Condonation
from app.db.models.enums import CondonationStatus, LoanStatus, ReversalStatus
from app.db.models.loan import Installment, Loan
from app.db.models.payment import Payment, PaymentAllocation, PaymentReversal, ReversalAllocation
from app.db.models.report_snapshot import ReportSnapshot, ReportSnapshotItem
from app.db.models.user import UserAccount
from app.db.session import derived_session
from app.schemas.reports import (
    CashDetailItem,
    CondonationDetailItem,
    DetailAllocation,
    InstallmentDetailItem,
    LoanDetailItem,
    ReportDetailItem,
    ReportDetailPage,
    ReportDetailRequest,
)
from app.services.reports import (
    _period_dates,
    _utc_period_bounds,
    effective_installment_ids,
    visible_loan_ids,
)

_PAGE_SIZE = 25
_BATCH_SIZE = 100
_ZERO = Decimal("0.00")


def _portfolio_items(
    db: Session, actor: CurrentUser, request: ReportDetailRequest, *,
    loan_id: UUID | None = None, loan_status: LoanStatus | None = None,
) -> Iterator[tuple[UUID, Decimal, ReportDetailItem]]:
    visible = visible_loan_ids(actor)
    active = select(Loan.id).where(
        Loan.lender_id == actor.lender_id,
        Loan.status.in_([LoanStatus.ACTIVO, LoanStatus.ATRASADO]),
        Loan.id.in_(visible),
        Loan.current_schedule_version_id.is_not(None),
    )
    if loan_id is not None:
        active = active.where(Loan.id == loan_id)
    if loan_status is not None:
        active = active.where(Loan.status == loan_status)
    installment_ids = effective_installment_ids(active)
    due = func.coalesce(Installment.adjusted_due_date, Installment.scheduled_due_date)
    base = (
        select(Installment, Loan, Borrower)
        .join(Loan, Loan.id == Installment.loan_id)
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .where(
            Installment.lender_id == actor.lender_id,
            Installment.id.in_(installment_ids),
            Installment.total_balance > 0,
        )
    )
    if request.metric == "active":
        loan_rows = db.execute(
            select(
                Loan.id,
                Borrower.full_name,
                Loan.disbursement_date,
                Loan.status,
                func.sum(Installment.principal_balance),
                func.sum(Installment.interest_balance),
                func.sum(Installment.total_balance),
            )
            .select_from(Installment)
            .join(Loan, Loan.id == Installment.loan_id)
            .join(Borrower, Borrower.id == Loan.borrower_id)
            .where(
                Installment.lender_id == actor.lender_id,
                Installment.id.in_(installment_ids),
                Installment.total_balance > 0,
            )
            .group_by(Loan.id, Borrower.full_name)
            .order_by(Borrower.full_name, Loan.id)
            .execution_options(yield_per=_BATCH_SIZE)
        )
        for loan_id, name, disbursed, loan_status, principal, interest, total in loan_rows:
            yield loan_id, total, LoanDetailItem(
                borrower_name=name,
                loan_id=loan_id,
                disbursement_date=disbursed,
                principal_balance=principal,
                interest_balance=interest,
                total_balance=total,
                loan_status=loan_status.value,
            )
        return

    if request.metric == "overdue":
        base = base.where(due < request.as_of)
    else:
        base = base.where(due == request.as_of)
    installment_rows = db.execute(
        base.add_columns(
            due,
            func.sum(Installment.total_balance).over(partition_by=Borrower.id),
        )
        .order_by(Borrower.full_name, Borrower.id, due, Loan.id, Installment.installment_number)
        .execution_options(yield_per=_BATCH_SIZE)
    )
    for row in installment_rows:
        installment, loan, borrower = row[0], row[1], row[2]
        due_date, borrower_total = row[-2], row[-1]
        yield loan.id, installment.total_balance, InstallmentDetailItem(
            borrower_name=borrower.full_name,
            borrower_id=borrower.id,
            loan_id=loan.id,
            installment_number=installment.installment_number,
            due_date=due_date,
            scheduled_amount=installment.total_scheduled,
            paid_amount=installment.principal_paid + installment.interest_paid,
            balance=installment.total_balance,
            status=installment.status.value,
            days_overdue=max((request.as_of - due_date).days, 0),
            borrower_overdue_total=borrower_total if request.metric == "overdue" else None,
        )


def _cash_items(
    db: Session, actor: CurrentUser, request: ReportDetailRequest, *, loan_id: UUID | None = None,
) -> Iterator[tuple[UUID, Decimal, ReportDetailItem]]:
    visible = visible_loan_ids(actor)
    start, end = _utc_period_bounds(request.start_date, request.end_date)
    payments = select(
        Payment.id.label("event_id"),
        Payment.id.label("payment_id"),
        Payment.received_at.label("event_at"),
        Payment.amount_received.label("contribution"),
        literal("payment").label("kind"),
        literal(None).label("reason"),
    ).where(
        Payment.lender_id == actor.lender_id,
        Payment.loan_id.in_(visible),
        Payment.received_at >= start,
        Payment.received_at < end,
    )
    if loan_id is not None:
        payments = payments.where(Payment.loan_id == loan_id)
    reversals = (
        select(
            PaymentReversal.id.label("event_id"),
            Payment.id.label("payment_id"),
            PaymentReversal.applied_at.label("event_at"),
            (-PaymentReversal.amount_reversed).label("contribution"),
            literal("reversal").label("kind"),
            PaymentReversal.reason.label("reason"),
        )
        .join(Payment, Payment.id == PaymentReversal.payment_id)
        .where(
            PaymentReversal.lender_id == actor.lender_id,
            PaymentReversal.status == ReversalStatus.APLICADA,
            PaymentReversal.applied_at >= start,
            PaymentReversal.applied_at < end,
            Payment.loan_id.in_(visible),
        )
    )
    if loan_id is not None:
        reversals = reversals.where(Payment.loan_id == loan_id)
    events = union_all(payments, reversals).subquery()
    rows = db.execute(
        select(events, Payment, Borrower, UserAccount)
        .join(Payment, Payment.id == events.c.payment_id)
        .join(Borrower, Borrower.id == Payment.borrower_id)
        .join(UserAccount, UserAccount.id == Payment.registered_by_user_id)
        .order_by(events.c.event_at.desc(), events.c.event_id)
        .execution_options(yield_per=_BATCH_SIZE)
    )
    for batch in rows.partitions(_BATCH_SIZE):
        payment_ids = {row.Payment.id for row in batch}
        allocations: dict[UUID, list[DetailAllocation]] = {}
        for payment_id, number, amount in db.execute(
            select(
                PaymentAllocation.payment_id,
                Installment.installment_number,
                PaymentAllocation.amount_total,
            )
            .join(Installment, Installment.id == PaymentAllocation.installment_id)
            .where(PaymentAllocation.payment_id.in_(payment_ids))
            .order_by(PaymentAllocation.payment_id, Installment.installment_number)
        ):
            allocations.setdefault(payment_id, []).append(
                DetailAllocation(installment_number=number, amount=amount)
            )
        reversal_ids = {row.event_id for row in batch if row.kind == "reversal"}
        reversal_allocations: dict[UUID, list[DetailAllocation]] = {}
        if reversal_ids:
            for reversal_id, number, amount in db.execute(
                select(
                    ReversalAllocation.reversal_id,
                    Installment.installment_number,
                    ReversalAllocation.amount_total_reversed,
                )
                .join(
                    PaymentAllocation,
                    PaymentAllocation.id == ReversalAllocation.payment_allocation_id,
                )
                .join(Installment, Installment.id == PaymentAllocation.installment_id)
                .where(ReversalAllocation.reversal_id.in_(reversal_ids))
                .order_by(ReversalAllocation.reversal_id, Installment.installment_number)
            ):
                reversal_allocations.setdefault(reversal_id, []).append(
                    DetailAllocation(installment_number=number, amount=amount)
                )
        for row in batch:
            payment = row.Payment
            allocated = (
                reversal_allocations.get(row.event_id, [])
                if row.kind == "reversal"
                else allocations.get(payment.id, [])
            )
            yield payment.loan_id, row.contribution, CashDetailItem(
                kind=row.kind,
                borrower_name=row.Borrower.full_name,
                loan_id=payment.loan_id,
                payment_id=payment.id,
                payment_received_at=payment.received_at,
                amount_received=payment.amount_received,
                event_at=row.event_at,
                contribution=row.contribution,
                registered_by=row.UserAccount.full_name or row.UserAccount.email,
                allocations=allocated,
                unapplied_amount=abs(row.contribution) - sum(
                    (item.amount for item in allocated), _ZERO
                ),
                reversal_reason=row.reason,
            )


def _condonation_items(
    db: Session, actor: CurrentUser, request: ReportDetailRequest, *, loan_id: UUID | None = None,
) -> Iterator[tuple[UUID, Decimal, ReportDetailItem]]:
    visible = visible_loan_ids(actor)
    start, end = _utc_period_bounds(request.start_date, request.end_date)
    statement = (
        select(Condonation, AuditEvent, Borrower, Installment, UserAccount)
        .join(AuditEvent, AuditEvent.entity_id == Condonation.id)
        .join(Loan, Loan.id == Condonation.loan_id)
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .join(Installment, Installment.id == Condonation.installment_id)
        .outerjoin(UserAccount, UserAccount.id == AuditEvent.actor_user_id)
        .where(
            Condonation.lender_id == actor.lender_id,
            Condonation.loan_id.in_(visible),
            Condonation.status == CondonationStatus.APLICADA,
            AuditEvent.lender_id == actor.lender_id,
            AuditEvent.action == "CONDONATION_APPLIED",
            AuditEvent.entity_type == "condonation",
            AuditEvent.created_at >= start,
            AuditEvent.created_at < end,
        )
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
    )
    if loan_id is not None:
        statement = statement.where(Condonation.loan_id == loan_id)
    rows = db.execute(statement.execution_options(yield_per=_BATCH_SIZE))
    for condonation, event, borrower, installment, user in rows:
        yield condonation.loan_id, condonation.total_amount, CondonationDetailItem(
            borrower_name=borrower.full_name,
            loan_id=condonation.loan_id,
            installment_number=installment.installment_number,
            amount=condonation.total_amount,
            applied_at=event.created_at,
            applied_by=(user.full_name or user.email) if user else None,
            reason=condonation.reason,
        )


def create_snapshot(
    db: Session, actor: CurrentUser, request: ReportDetailRequest
) -> ReportDetailPage:
    """Capture a single metric in a repeatable-read transaction."""
    visible_loan_ids(actor)
    _period_dates(request.start_date, request.end_date, request.as_of)
    assert actor.lender_id is not None
    now = datetime.now(UTC)
    with derived_session(db) as capture:
        capture.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        capture.execute(delete(ReportSnapshot).where(ReportSnapshot.expires_at <= now))
        snapshot = ReportSnapshot(
            lender_id=actor.lender_id,
            user_id=actor.user_id,
            metric=request.metric,
            as_of=request.as_of,
            period_start=request.start_date,
            period_end=request.end_date,
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        capture.add(snapshot)
        capture.flush()
        if request.metric in ("active", "overdue", "today"):
            items = _portfolio_items(capture, actor, request)
        elif request.metric == "cash":
            items = _cash_items(capture, actor, request)
        else:
            items = _condonation_items(capture, actor, request)
        batch: list[dict[str, object]] = []
        for position, (loan_id, contribution, item) in enumerate(items, start=1):
            batch.append(
                {
                    "snapshot_id": snapshot.id,
                    "position": position,
                    "loan_id": loan_id,
                    "contribution": contribution,
                    "payload": item.model_dump(mode="json"),
                }
            )
            if len(batch) == _BATCH_SIZE:
                capture.execute(insert(ReportSnapshotItem), batch)
                batch.clear()
        if batch:
            capture.execute(insert(ReportSnapshotItem), batch)
        snapshot_id = snapshot.id
        capture.commit()
    return get_snapshot_page(db, actor, snapshot_id, 1)


def get_snapshot_page(
    db: Session, actor: CurrentUser, snapshot_id: UUID, page: int
) -> ReportDetailPage:
    visible = visible_loan_ids(actor)
    snapshot = db.scalar(
        select(ReportSnapshot).where(
            ReportSnapshot.id == snapshot_id,
            ReportSnapshot.lender_id == actor.lender_id,
            ReportSnapshot.user_id == actor.user_id,
        )
    )
    if snapshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Detalle no encontrado.")
    if snapshot.metric.startswith("export_"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Detalle no encontrado.")
    if snapshot.expires_at <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="El detalle venció. Actualiza el indicador para volver a consultarlo.",
        )
    inaccessible = db.scalar(
        select(ReportSnapshotItem.snapshot_id)
        .where(
            ReportSnapshotItem.snapshot_id == snapshot.id,
            ReportSnapshotItem.loan_id.not_in(visible),
        )
        .limit(1)
    )
    if inaccessible is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tus asignaciones cambiaron. Actualiza el indicador.",
        )
    total, count = db.execute(
        select(
            func.coalesce(func.sum(ReportSnapshotItem.contribution), _ZERO),
            func.count(),
        ).where(ReportSnapshotItem.snapshot_id == snapshot.id)
    ).one()
    payloads: list[dict[str, Any]] = list(db.scalars(
        select(ReportSnapshotItem.payload)
        .where(ReportSnapshotItem.snapshot_id == snapshot.id)
        .order_by(ReportSnapshotItem.position)
        .offset((page - 1) * _PAGE_SIZE)
        .limit(_PAGE_SIZE)
    ).all())
    return ReportDetailPage.model_validate(
        {
            "snapshot_id": snapshot.id,
            "metric": snapshot.metric,
            "as_of": snapshot.as_of,
            "period_start": snapshot.period_start,
            "period_end": snapshot.period_end,
            "captured_at": snapshot.created_at,
            "expires_at": snapshot.expires_at,
            "total_amount": total,
            "total_count": count,
            "page": page,
            "page_size": _PAGE_SIZE,
            "items": payloads,
        }
    )
