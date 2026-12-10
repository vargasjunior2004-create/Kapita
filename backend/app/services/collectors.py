"""Collector-scoped activity and lender-owned collector management queries."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.selectable import Subquery

from app.core.identity import CurrentUser, load_roles
from app.db.models.borrower import Borrower
from app.db.models.cash_settlement import CashSettlement
from app.db.models.collection import CollectorAssignment
from app.db.models.enums import CollectorAssignmentStatus, ReversalStatus, RoleCode
from app.db.models.loan import Loan
from app.db.models.payment import Payment, PaymentReversal
from app.db.models.user import Role, UserAccount, UserRole
from app.schemas.collectors import (
    CollectorAttendedBorrower,
    CollectorAttendedBorrowerPage,
    CollectorDashboard,
    CollectorLoan,
    CollectorLoanPage,
    CollectorPage,
    CollectorPayment,
    CollectorPaymentPage,
    CollectorSummary,
)
from app.services import cash_settlements
from app.services.accounts import get_manageable_user

_ZONE = ZoneInfo("America/La_Paz")
_ZERO = Decimal("0.00")


def _period(
    start_date: date | None, end_date: date | None
) -> tuple[date, date, datetime, datetime]:
    today = cash_settlements._now().astimezone(_ZONE).date()
    start, end = start_date or today, end_date or today
    if start > end:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    if end == date.max:
        raise HTTPException(422, "La fecha final está fuera del rango permitido.")
    return (
        start,
        end,
        datetime.combine(start, time.min, tzinfo=_ZONE),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=_ZONE),
    )


def _owner(actor: CurrentUser) -> UUID:
    if not actor.is_lender_owner or actor.lender_id is None or actor.is_platform_admin:
        raise HTTPException(403, "Solo el prestamista puede gestionar cobradores.")
    return actor.lender_id


def _collector(actor: CurrentUser) -> UUID:
    if actor.lender_id is None or actor.is_platform_admin or actor.is_lender_owner:
        raise HTTPException(403, "Solo un cobrador puede consultar su actividad.")
    if RoleCode.COLLECTOR not in actor.roles:
        raise HTTPException(403, "Solo un cobrador puede consultar su actividad.")
    return actor.lender_id


def _payment_rows(
    lender_id: UUID, start: datetime, end: datetime, *, include_reversed: bool = False
) -> Subquery:
    reversals = (
        select(
            PaymentReversal.payment_id.label("payment_id"),
            func.sum(PaymentReversal.amount_reversed).label("reversed"),
        )
        .where(
            PaymentReversal.lender_id == lender_id,
            PaymentReversal.status == ReversalStatus.APLICADA,
        )
        .group_by(PaymentReversal.payment_id)
        .subquery()
    )
    net = Payment.amount_received - func.coalesce(reversals.c.reversed, _ZERO)
    statement = (
        select(
            Payment.id.label("id"),
            Payment.loan_id.label("loan_id"),
            Payment.borrower_id.label("borrower_id"),
            Payment.registered_by_user_id.label("collector_id"),
            Payment.received_at.label("received_at"),
            Payment.amount_received.label("amount_received"),
            Payment.payment_method.label("payment_method"),
            Payment.status.label("status"),
            net.label("net_amount"),
        )
        .outerjoin(reversals, reversals.c.payment_id == Payment.id)
        .where(
            Payment.lender_id == lender_id,
            Payment.received_at >= start,
            Payment.received_at < end,
        )
    )
    if not include_reversed:
        statement = statement.where(net > _ZERO)
    return statement.subquery()


def _managed_collector(db: Session, actor: CurrentUser, collector_id: UUID) -> None:
    _owner(actor)
    account = get_manageable_user(db, actor, collector_id)
    if RoleCode.COLLECTOR not in load_roles(db, account):
        raise HTTPException(404, "Cobrador no encontrado.")


def collector_loans(
    db: Session,
    actor: CurrentUser,
    collector_id: UUID,
    *,
    search: str | None,
    assigned_only: bool,
    page: int,
    page_size: int,
) -> CollectorLoanPage:
    lender_id = _owner(actor)
    _managed_collector(db, actor, collector_id)
    statement = (
        select(Loan, Borrower.full_name, CollectorAssignment.id.label("assignment_id"))
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .outerjoin(
            CollectorAssignment,
            (CollectorAssignment.loan_id == Loan.id)
            & (CollectorAssignment.lender_id == lender_id)
            & (CollectorAssignment.collector_user_id == collector_id)
            & (CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE),
        )
        .where(Loan.lender_id == lender_id, Borrower.lender_id == lender_id)
    )
    if assigned_only:
        statement = statement.where(CollectorAssignment.id.is_not(None))
    if search and search.strip():
        term = f"%{search.strip()}%"
        statement = statement.where(
            Borrower.full_name.ilike(term)
            | Borrower.document_number.ilike(term)
            | Borrower.phone.ilike(term)
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(Borrower.full_name, Loan.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CollectorLoanPage(
        items=[
            CollectorLoan(
                id=loan.id,
                borrower_id=loan.borrower_id,
                borrower_name=name,
                loan_status=loan.status.value,
                assignment_id=assignment_id,
            )
            for loan, name, assignment_id in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def list_collectors(
    db: Session,
    actor: CurrentUser,
    *,
    start_date: date | None,
    end_date: date | None,
    search: str | None,
    status_filter: str | None,
    page: int,
    page_size: int,
) -> CollectorPage:
    lender_id = _owner(actor)
    _, _, start, end = _period(start_date, end_date)
    payments = _payment_rows(lender_id, start, end)
    payment_totals = (
        select(
            payments.c.collector_id,
            func.sum(payments.c.net_amount).label("collected"),
            func.count(func.distinct(payments.c.borrower_id)).label("borrowers_attended"),
        )
        .group_by(payments.c.collector_id)
        .subquery()
    )
    assignments = (
        select(
            CollectorAssignment.collector_user_id.label("collector_id"),
            func.count(func.distinct(CollectorAssignment.loan_id)).label("loan_count"),
        )
        .where(
            CollectorAssignment.lender_id == lender_id,
            CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
        )
        .group_by(CollectorAssignment.collector_user_id)
        .subquery()
    )
    ranked_settlements = (
        select(
            CashSettlement.collector_user_id.label("collector_id"),
            CashSettlement.settlement_date.label("settlement_date"),
            CashSettlement.status.label("status"),
            func.row_number()
            .over(
                partition_by=CashSettlement.collector_user_id,
                order_by=(CashSettlement.created_at.desc(), CashSettlement.id.desc()),
            )
            .label("rank"),
        )
        .where(CashSettlement.lender_id == lender_id)
        .subquery()
    )
    statement = (
        select(
            UserAccount,
            func.coalesce(assignments.c.loan_count, 0),
            func.coalesce(payment_totals.c.borrowers_attended, 0),
            func.coalesce(payment_totals.c.collected, _ZERO),
            ranked_settlements.c.settlement_date,
            ranked_settlements.c.status,
        )
        .join(UserRole, UserRole.user_id == UserAccount.id)
        .join(Role, Role.id == UserRole.role_id)
        .outerjoin(assignments, assignments.c.collector_id == UserAccount.id)
        .outerjoin(payment_totals, payment_totals.c.collector_id == UserAccount.id)
        .outerjoin(
            ranked_settlements,
            (ranked_settlements.c.collector_id == UserAccount.id)
            & (ranked_settlements.c.rank == 1),
        )
        .where(
            UserAccount.lender_id == lender_id,
            UserRole.lender_id == lender_id,
            Role.code == RoleCode.COLLECTOR,
        )
    )
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            UserAccount.full_name.ilike(term) | UserAccount.email.ilike(term)
        )
    if status_filter:
        if status_filter not in {"ACTIVE", "INACTIVE", "SUSPENDED"}:
            raise HTTPException(422, "Estado de usuario no válido.")
        statement = statement.where(UserAccount.status == status_filter)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(UserAccount.full_name, UserAccount.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items: list[CollectorSummary] = []
    for row in rows:
        user = cast(UserAccount, row[0])
        items.append(
            CollectorSummary(
                id=user.id,
                full_name=user.full_name,
                email=user.email,
                status=user.status.value,
                assigned_loans=row[1],
                borrowers_attended=row[2],
                collected_amount=row[3],
                last_settlement_date=row[4],
                last_settlement_status=row[5],
            )
        )
    return CollectorPage(items=items, total=total, page=page, page_size=page_size)


def own_payments(
    db: Session,
    actor: CurrentUser,
    *,
    start_date: date | None,
    end_date: date | None,
    page: int,
    page_size: int,
    valid_only: bool = False,
) -> CollectorPaymentPage:
    lender_id = _collector(actor)
    return _collector_payments(
        db, lender_id, actor.user_id, start_date, end_date, page, page_size, valid_only=valid_only
    )


def managed_payments(
    db: Session,
    actor: CurrentUser,
    collector_id: UUID,
    *,
    start_date: date | None,
    end_date: date | None,
    page: int,
    page_size: int,
) -> CollectorPaymentPage:
    lender_id = _owner(actor)
    _managed_collector(db, actor, collector_id)
    return _collector_payments(db, lender_id, collector_id, start_date, end_date, page, page_size)


def _collector_payments(
    db: Session,
    lender_id: UUID,
    collector_id: UUID,
    start_date: date | None,
    end_date: date | None,
    page: int,
    page_size: int,
    *,
    valid_only: bool = False,
) -> CollectorPaymentPage:
    _, _, start, end = _period(start_date, end_date)
    payments = _payment_rows(lender_id, start, end, include_reversed=not valid_only)
    statement = (
        select(payments, Borrower.full_name)
        .join(Borrower, Borrower.id == payments.c.borrower_id)
        .where(payments.c.collector_id == collector_id)
    )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(payments.c.received_at.desc(), payments.c.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CollectorPaymentPage(
        items=[
            CollectorPayment(
                id=row.id,
                loan_id=row.loan_id,
                borrower_name=row.full_name,
                received_at=row.received_at,
                amount_received=row.amount_received,
                net_amount=row.net_amount,
                payment_method=row.payment_method,
                status=row.status.value,
            )
            for row in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def attended_borrowers(
    db: Session,
    actor: CurrentUser,
    *,
    start_date: date | None,
    end_date: date | None,
    page: int,
    page_size: int,
) -> CollectorAttendedBorrowerPage:
    lender_id = _collector(actor)
    _, _, start, end = _period(start_date, end_date)
    payments = _payment_rows(lender_id, start, end)
    statement = (
        select(
            Borrower.id,
            Borrower.full_name,
            func.count(payments.c.id),
            func.sum(payments.c.net_amount),
        )
        .join(payments, payments.c.borrower_id == Borrower.id)
        .where(Borrower.lender_id == lender_id, payments.c.collector_id == actor.user_id)
        .group_by(Borrower.id, Borrower.full_name)
    )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(Borrower.full_name, Borrower.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CollectorAttendedBorrowerPage(
        items=[
            CollectorAttendedBorrower(
                borrower_id=row[0],
                borrower_name=row[1],
                payment_count=row[2],
                collected_amount=row[3],
            )
            for row in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def dashboard(
    db: Session, actor: CurrentUser, *, start_date: date | None, end_date: date | None
) -> CollectorDashboard:
    lender_id = _collector(actor)
    start_date, end_date, start, end = _period(start_date, end_date)
    payments = _payment_rows(lender_id, start, end)
    counts = db.execute(
        select(
            func.count(payments.c.id),
            func.coalesce(func.sum(payments.c.net_amount), _ZERO),
            func.count(func.distinct(payments.c.borrower_id)),
        ).where(payments.c.collector_id == actor.user_id)
    ).one()
    preview = cash_settlements.preview(db, actor)
    open_settlements = list(
        db.scalars(
            select(CashSettlement)
            .where(
                CashSettlement.lender_id == lender_id,
                CashSettlement.collector_user_id == actor.user_id,
                CashSettlement.status.in_(["SUBMITTED", "OBSERVED"]),
            )
            .order_by(CashSettlement.created_at.desc(), CashSettlement.id.desc())
        ).all()
    )
    open_summaries = cash_settlements._summaries(db, open_settlements)
    last, _ = cash_settlements.list_settlements(db, actor, page=1, page_size=1)
    has_issue = preview.expected_amount is None or any(
        item.reversal_incidents for item in open_summaries
    )
    pending = None
    if not has_issue and preview.expected_amount is not None:
        pending = preview.expected_amount + sum(
            (max(-item.difference, _ZERO) for item in open_summaries), _ZERO
        )
    return CollectorDashboard(
        start_date=start_date,
        end_date=end_date,
        payment_count=counts[0],
        collected_amount=counts[1],
        borrowers_attended=counts[2],
        cash_pending=pending,
        cash_issue="Hay pagos o arqueos que requieren revisión." if has_issue else None,
        last_settlement=last[0] if last else None,
        current_settlement_status=open_summaries[0].status if open_summaries else None,
    )
