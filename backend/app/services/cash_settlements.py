"""Cash settlement operations backed by existing payment records."""

from collections import defaultdict
from datetime import UTC, date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import Borrower
from app.db.models.cash_settlement import (
    CashPaymentReview,
    CashSettlement,
    CashSettlementDelivery,
    CashSettlementItem,
)
from app.db.models.enums import ReversalStatus, RoleCode, UserStatus
from app.db.models.loan import Loan
from app.db.models.payment import Payment, PaymentReversal
from app.db.models.user import Role, UserAccount, UserRole
from app.schemas.cash_settlements import (
    CashDeliveryCreate,
    CashDeliveryItem,
    CashObservation,
    CashPaymentItem,
    CashPaymentReviewItem,
    CashPreview,
    CashResubmission,
    CashReviewCreate,
    CashSettlementCreate,
    CashSettlementDetail,
    CashSettlementSummary,
)
from app.services.audit import record_event
from app.services.cash_reconciliation import (
    ZERO,
    CashDelivery,
    PaymentMedium,
    ReconciliationPayment,
    ReconciliationReversal,
    payment_medium,
    reconcile_deliveries,
    reconcile_payments,
    validate_confirmation,
)

START_DATE = date(2026, 12, 6)
_ZONE = ZoneInfo("America/La_Paz")
_START_UTC = datetime.combine(START_DATE, time.min, tzinfo=_ZONE).astimezone(UTC)


def _now() -> datetime:
    return datetime.now(UTC)


def _scope(actor: CurrentUser) -> UUID:
    if actor.lender_id is None or actor.is_platform_admin:
        raise HTTPException(403, "No autorizado para consultar arqueos.")
    if not actor.is_lender_owner and RoleCode.COLLECTOR not in actor.roles:
        raise HTTPException(403, "No autorizado para consultar arqueos.")
    return actor.lender_id


def _collector(actor: CurrentUser) -> UUID:
    _scope(actor)
    if actor.is_lender_owner or RoleCode.COLLECTOR not in actor.roles:
        raise HTTPException(403, "Solo el cobrador puede presentar su arqueo.")
    return actor.user_id


def _owner(actor: CurrentUser) -> UUID:
    lender_id = _scope(actor)
    if not actor.is_lender_owner:
        raise HTTPException(403, "Solo el prestamista puede verificar arqueos.")
    return lender_id


def _lock_loans(db: Session, lender_id: UUID, loan_ids: set[UUID]) -> None:
    if loan_ids:
        db.scalars(
            select(Loan.id)
            .where(Loan.lender_id == lender_id, Loan.id.in_(loan_ids))
            .order_by(Loan.id)
            .with_for_update()
        ).all()


def _lock_request_id(db: Session, request_id: UUID, namespace: int) -> None:
    db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(str(request_id), namespace)))
    )


def _payments(
    db: Session, lender_id: UUID, payment_ids: list[UUID], *, lock: bool = False
) -> list[tuple[Payment, str]]:
    statement = (
        select(Payment, Borrower.full_name)
        .join(Borrower, Borrower.id == Payment.borrower_id)
        .where(Payment.lender_id == lender_id, Payment.id.in_(payment_ids))
        .order_by(Payment.received_at, Payment.id)
    )
    if lock:
        statement = statement.with_for_update(of=Payment)
    return [(payment, name) for payment, name in db.execute(statement).all()]


def _reversals(db: Session, payment_ids: list[UUID]) -> dict[UUID, list[PaymentReversal]]:
    result: dict[UUID, list[PaymentReversal]] = defaultdict(list)
    if payment_ids:
        rows = db.scalars(
            select(PaymentReversal)
            .where(
                PaymentReversal.payment_id.in_(payment_ids),
                PaymentReversal.status == ReversalStatus.APLICADA,
            )
            .order_by(PaymentReversal.applied_at, PaymentReversal.id)
        )
        for reversal in rows:
            result[reversal.payment_id].append(reversal)
    return result


def _reviews(db: Session, payment_ids: list[UUID]) -> dict[UUID, CashPaymentReview]:
    result: dict[UUID, CashPaymentReview] = {}
    if payment_ids:
        rows = db.scalars(
            select(CashPaymentReview)
            .where(CashPaymentReview.payment_id.in_(payment_ids))
            .order_by(CashPaymentReview.version.desc())
        )
        for review in rows:
            result.setdefault(review.payment_id, review)
    return result


def _payment_item(
    payment: Payment,
    borrower_name: str,
    reversals: list[PaymentReversal],
    review: CashPaymentReview | None,
) -> CashPaymentItem:
    medium = payment_medium(
        payment.payment_method, PaymentMedium(review.medium) if review else None
    )
    inputs = ReconciliationPayment(
        payment_id=payment.id,
        amount_received=payment.amount_received,
        payment_method=payment.payment_method,
        reversals=tuple(
            ReconciliationReversal(item.id, item.amount_reversed, item.status) for item in reversals
        ),
        verified_medium=PaymentMedium(review.medium) if review else None,
        verified_cash_received=review.verified_cash_received if review else None,
        verified_reversal_ids=frozenset(UUID(item) for item in review.reversal_ids)
        if review
        else frozenset(),
    )
    issue = None
    cash_amount = None
    accounting_amount = None
    try:
        totals = reconcile_payments([inputs])
        cash_amount = totals.cash_expected
        accounting_amount = totals.cash_net_accounting + totals.electronic_net_accounting
    except ValueError as exc:
        issue = str(exc)
    return CashPaymentItem(
        payment_id=payment.id,
        loan_id=payment.loan_id,
        borrower_name=borrower_name,
        received_at=payment.received_at,
        amount_received=payment.amount_received,
        payment_method=payment.payment_method,
        medium=medium,
        cash_amount=cash_amount,
        accounting_amount=accounting_amount,
        issue=issue,
    )


def _candidate_ids(db: Session, lender_id: UUID, collector_id: UUID) -> list[tuple[UUID, UUID]]:
    return list(
        db.execute(
            select(Payment.id, Payment.loan_id)
            .where(
                Payment.lender_id == lender_id,
                Payment.registered_by_user_id == collector_id,
                Payment.received_at >= _START_UTC,
                Payment.received_at <= _now(),
                ~select(CashSettlementItem.id)
                .where(CashSettlementItem.payment_id == Payment.id)
                .exists(),
            )
            .order_by(Payment.received_at, Payment.id)
        ).all()
    )


def _preview(
    db: Session, lender_id: UUID, rows: list[tuple[Payment, str]]
) -> tuple[CashPreview, dict[UUID, list[PaymentReversal]]]:
    ids = [payment.id for payment, _ in rows]
    reversals = _reversals(db, ids)
    reviews = _reviews(db, ids)
    items = [
        _payment_item(payment, name, reversals.get(payment.id, []), reviews.get(payment.id))
        for payment, name in rows
    ]
    unresolved = any(item.issue for item in items)
    cash = sum((item.cash_amount or ZERO for item in items), ZERO)
    accounting_cash = sum(
        (item.accounting_amount or ZERO for item in items if item.medium == PaymentMedium.CASH),
        ZERO,
    )
    accounting_electronic = sum(
        (
            item.accounting_amount or ZERO
            for item in items
            if item.medium == PaymentMedium.ELECTRONIC
        ),
        ZERO,
    )
    return (
        CashPreview(
            cutoff_date=START_DATE,
            expected_amount=None if unresolved else cash,
            accounting_cash=None if unresolved else accounting_cash,
            accounting_electronic=None if unresolved else accounting_electronic,
            cash_payment_count=sum(item.medium == PaymentMedium.CASH for item in items),
            payments=items,
            total=len(items),
            page=1,
            page_size=max(len(items), 1),
        ),
        reversals,
    )


def _preview_page(result: CashPreview, page: int, page_size: int) -> CashPreview:
    start = (page - 1) * page_size
    return result.model_copy(update={
        "payments": result.payments[start : start + page_size],
        "page": page,
        "page_size": page_size,
    })


def preview(db: Session, actor: CurrentUser, *, page: int = 1, page_size: int = 20) -> CashPreview:
    lender_id = _scope(actor)
    collector_id = _collector(actor)
    candidates = _candidate_ids(db, lender_id, collector_id)
    result, _ = _preview(db, lender_id, _payments(db, lender_id, [item[0] for item in candidates]))
    return _preview_page(result, page, page_size)


def collector_preview(
    db: Session, actor: CurrentUser, collector_id: UUID, *, page: int = 1, page_size: int = 20
) -> CashPreview:
    lender_id = _owner(actor)
    exists = db.scalar(
        select(UserAccount.id)
        .join(UserRole, UserRole.user_id == UserAccount.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserAccount.id == collector_id,
            UserAccount.lender_id == lender_id,
            UserRole.lender_id == lender_id,
            Role.code == RoleCode.COLLECTOR,
        )
    )
    if exists is None:
        raise HTTPException(404, "Cobrador no encontrado.")
    candidates = _candidate_ids(db, lender_id, collector_id)
    result, _ = _preview(db, lender_id, _payments(db, lender_id, [item[0] for item in candidates]))
    return _preview_page(result, page, page_size)


def review_payment(
    db: Session, actor: CurrentUser, payment_id: UUID, payload: CashReviewCreate
) -> None:
    lender_id = _owner(actor)
    payment_info = db.execute(
        select(Payment.loan_id).where(Payment.id == payment_id, Payment.lender_id == lender_id)
    ).one_or_none()
    if payment_info is None:
        raise HTTPException(404, "Pago no encontrado.")
    settlement_id = db.scalar(
        select(CashSettlementItem.settlement_id).where(CashSettlementItem.payment_id == payment_id)
    )
    if settlement_id is not None:
        settlement = _settlement(db, actor, settlement_id, lock=True)
        if settlement.status == "SUBMITTED":
            raise HTTPException(409, "Observe el arqueo antes de corregir el pago.")
    _lock_loans(db, lender_id, {payment_info.loan_id})
    current_settlement_id = db.scalar(
        select(CashSettlementItem.settlement_id).where(CashSettlementItem.payment_id == payment_id)
    )
    if current_settlement_id != settlement_id:
        raise HTTPException(409, "El pago fue presentado en un arqueo; vuelva a intentarlo.")
    rows = _payments(db, lender_id, [payment_id], lock=True)
    if not rows:
        raise HTTPException(404, "Pago no encontrado.")
    payment, name = rows[0]
    reversals = _reversals(db, [payment.id]).get(payment.id, [])
    review = CashPaymentReview(
        lender_id=lender_id,
        payment_id=payment.id,
        version=(
            db.scalar(
                select(func.max(CashPaymentReview.version)).where(
                    CashPaymentReview.payment_id == payment.id
                )
            )
            or 0
        )
        + 1,
        medium=payload.medium.value,
        verified_cash_received=payload.verified_cash_received,
        reversal_ids=[str(item.id) for item in reversals],
        reason=payload.reason,
        reviewed_by_user_id=actor.user_id,
        created_at=_now(),
    )
    try:
        item = _payment_item(payment, name, reversals, review)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if item.issue:
        raise HTTPException(422, item.issue)
    db.add(review)
    record_event(
        db,
        action="CASH_PAYMENT_REVIEWED",
        entity_type="payment",
        actor=actor,
        entity_id=payment.id,
        after={
            "medium": review.medium,
            "verified_cash_received": str(review.verified_cash_received),
            "reversal_ids": review.reversal_ids,
        },
        reason=payload.reason,
    )
    db.commit()


def create_settlement(
    db: Session, actor: CurrentUser, payload: CashSettlementCreate
) -> CashSettlementDetail:
    lender_id = _scope(actor)
    collector_id = _collector(actor)
    account = db.scalar(
        select(UserAccount)
        .where(UserAccount.id == collector_id, UserAccount.lender_id == lender_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if account is None or account.status != UserStatus.ACTIVE:
        raise HTTPException(403, "La cuenta no está activa.")
    _lock_request_id(db, payload.request_id, 1)
    existing = db.get(CashSettlement, payload.request_id)
    if existing is not None:
        if (
            existing.lender_id != lender_id
            or existing.collector_user_id != collector_id
            or existing.initial_delivered_amount != payload.delivered_amount
            or existing.initial_observation != payload.observation
            or existing.initial_shortfall_justification != payload.shortfall_justification
        ):
            raise HTTPException(409, "La solicitud ya fue utilizada con otros datos.")
        return settlement_detail(db, actor, existing.id)
    if payload.delivered_amount > ZERO:
        _lock_request_id(db, payload.request_id, 2)
        if db.get(CashSettlementDelivery, payload.request_id) is not None:
            raise HTTPException(409, "La solicitud ya fue utilizada con otros datos.")
    candidates = _candidate_ids(db, lender_id, collector_id)
    _lock_loans(db, lender_id, {item[1] for item in candidates})
    rows = _payments(db, lender_id, [item[0] for item in candidates], lock=True)
    result, reversals = _preview(db, lender_id, rows)
    if result.expected_amount is None:
        raise HTTPException(409, "Hay pagos que requieren revisión del prestamista.")
    cash_items = [item for item in result.payments if item.medium == PaymentMedium.CASH]
    if not cash_items:
        raise HTTPException(409, "No hay pagos en efectivo pendientes de rendición.")
    if payload.delivered_amount < result.expected_amount and not (
        payload.shortfall_justification and payload.shortfall_justification.strip()
    ):
        raise HTTPException(422, "La justificación del faltante es obligatoria.")
    settlement = CashSettlement(
        id=payload.request_id,
        lender_id=lender_id,
        collector_user_id=collector_id,
        settlement_date=_now().astimezone(_ZONE).date(),
        expected_amount=result.expected_amount,
        initial_delivered_amount=payload.delivered_amount,
        initial_observation=payload.observation,
        initial_shortfall_justification=payload.shortfall_justification,
        shortfall_justification=payload.shortfall_justification,
        status="SUBMITTED",
        observation=payload.observation,
    )
    db.add(settlement)
    db.flush()
    for item in cash_items:
        assert item.cash_amount is not None and item.accounting_amount is not None
        db.add(
            CashSettlementItem(
                settlement_id=settlement.id,
                payment_id=item.payment_id,
                medium=PaymentMedium.CASH.value,
                expected_amount=item.cash_amount,
                accounting_amount=item.accounting_amount,
                reversal_ids=[str(r.id) for r in reversals.get(item.payment_id, [])],
            )
        )
    if payload.delivered_amount > ZERO:
        db.add(
            CashSettlementDelivery(
                id=payload.request_id,
                settlement_id=settlement.id,
                amount=payload.delivered_amount,
                registered_by_user_id=actor.user_id,
            )
        )
    record_event(
        db,
        action="CASH_SETTLEMENT_SUBMITTED",
        entity_type="cash_settlement",
        actor=actor,
        entity_id=settlement.id,
        after={
            "expected": str(settlement.expected_amount),
            "payment_ids": [str(i.payment_id) for i in cash_items],
            "shortfall_justification": settlement.shortfall_justification,
        },
    )
    db.commit()
    return settlement_detail(db, actor, settlement.id)


def _settlement(
    db: Session, actor: CurrentUser, settlement_id: UUID, *, lock: bool = False
) -> CashSettlement:
    lender_id = _scope(actor)
    statement = select(CashSettlement).where(
        CashSettlement.id == settlement_id, CashSettlement.lender_id == lender_id
    )
    if not actor.is_lender_owner:
        statement = statement.where(CashSettlement.collector_user_id == actor.user_id)
    if lock:
        statement = statement.with_for_update()
    result = db.scalar(statement)
    if result is None:
        raise HTTPException(404, "Arqueo no encontrado.")
    return result


def _summaries(db: Session, settlements: list[CashSettlement]) -> list[CashSettlementSummary]:
    if not settlements:
        return []
    settlement_ids = [item.id for item in settlements]
    collector_ids = {item.collector_user_id for item in settlements}
    names = {
        row.id: row.full_name or row.email
        for row in db.execute(
            select(UserAccount.id, UserAccount.full_name, UserAccount.email).where(
                UserAccount.id.in_(collector_ids)
            )
        ).all()
    }
    items = list(
        db.scalars(
            select(CashSettlementItem).where(CashSettlementItem.settlement_id.in_(settlement_ids))
        ).all()
    )
    totals = {
        row[0]: row[1]
        for row in db.execute(
            select(
                CashSettlementDelivery.settlement_id,
                func.coalesce(func.sum(CashSettlementDelivery.amount), ZERO),
            )
            .where(CashSettlementDelivery.settlement_id.in_(settlement_ids))
            .group_by(CashSettlementDelivery.settlement_id)
        )
    }
    payment_ids = [item.payment_id for item in items]
    reversals = _reversals(db, payment_ids)
    reviews = _reviews(db, payment_ids)
    counts: dict[UUID, int] = defaultdict(int)
    incidents: dict[UUID, int] = defaultdict(int)
    by_id = {settlement.id: settlement for settlement in settlements}
    for item in items:
        counts[item.settlement_id] += 1
        current_ids = {str(r.id) for r in reversals.get(item.payment_id, [])}
        review = reviews.get(item.payment_id)
        if (
            by_id[item.settlement_id].status == "CONFIRMED"
            and review is not None
            and (
                review.medium != item.medium
                or (
                    review.verified_cash_received is not None
                    and review.verified_cash_received != item.expected_amount
                )
            )
        ):
            incidents[item.settlement_id] += 1
            continue
        if current_ids != set(item.reversal_ids):
            if (
                by_id[item.settlement_id].status != "CONFIRMED"
                or review is None
                or set(review.reversal_ids) != current_ids
            ):
                incidents[item.settlement_id] += 1
    result: list[CashSettlementSummary] = []
    for settlement in settlements:
        delivered = totals.get(settlement.id, ZERO)
        result.append(
            CashSettlementSummary(
                id=settlement.id,
                collector_user_id=settlement.collector_user_id,
                collector_name=names.get(settlement.collector_user_id) or "Cobrador",
                settlement_date=settlement.settlement_date,
                expected_amount=settlement.expected_amount,
                delivered_amount=delivered,
                difference=delivered - settlement.expected_amount,
                status=settlement.status,
                observation=settlement.observation,
                shortfall_justification=settlement.shortfall_justification,
                confirmed_by_user_id=settlement.confirmed_by_user_id,
                confirmed_at=settlement.confirmed_at,
                created_at=settlement.created_at,
                payment_count=counts[settlement.id],
                reversal_incidents=incidents[settlement.id],
            )
        )
    return result


def list_settlements(
    db: Session,
    actor: CurrentUser,
    *,
    collector_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CashSettlementSummary], int]:
    lender_id = _scope(actor)
    statement = select(CashSettlement).where(CashSettlement.lender_id == lender_id)
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    if start_date:
        statement = statement.where(CashSettlement.settlement_date >= start_date)
    if end_date:
        statement = statement.where(CashSettlement.settlement_date <= end_date)
    if not actor.is_lender_owner:
        if collector_id is not None and collector_id != actor.user_id:
            raise HTTPException(404, "Cobrador no encontrado.")
        statement = statement.where(CashSettlement.collector_user_id == actor.user_id)
    elif collector_id is not None:
        statement = statement.where(CashSettlement.collector_user_id == collector_id)
    count = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = list(
        db.scalars(
            statement.order_by(CashSettlement.created_at.desc(), CashSettlement.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return _summaries(db, rows), count


def settlement_detail(
    db: Session, actor: CurrentUser, settlement_id: UUID, *, page: int = 1, page_size: int = 20
) -> CashSettlementDetail:
    settlement = _settlement(db, actor, settlement_id)
    summary = _summaries(db, [settlement])[0]
    items = list(
        db.scalars(
            select(CashSettlementItem)
            .where(CashSettlementItem.settlement_id == settlement.id)
            .order_by(CashSettlementItem.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    ids = [item.payment_id for item in items]
    payments = {
        payment.id: (payment, name) for payment, name in _payments(db, settlement.lender_id, ids)
    }
    reversals = _reversals(db, ids)
    review_history: dict[UUID, list[CashPaymentReviewItem]] = defaultdict(list)
    if ids:
        for review, name, email in db.execute(
            select(CashPaymentReview, UserAccount.full_name, UserAccount.email)
            .join(UserAccount, UserAccount.id == CashPaymentReview.reviewed_by_user_id)
            .where(CashPaymentReview.payment_id.in_(ids))
            .order_by(CashPaymentReview.version)
        ):
            review_history[review.payment_id].append(
                CashPaymentReviewItem(
                    version=review.version,
                    medium=PaymentMedium(review.medium),
                    verified_cash_received=review.verified_cash_received,
                    reason=review.reason,
                    reviewed_by_user_id=review.reviewed_by_user_id,
                    reviewer_name=name or email,
                    created_at=review.created_at,
                )
            )
    details: list[CashPaymentItem] = []
    for item in items:
        payment, name = payments[item.payment_id]
        changed = {str(r.id) for r in reversals.get(payment.id, [])} != set(item.reversal_ids)
        details.append(
            CashPaymentItem(
                payment_id=payment.id,
                loan_id=payment.loan_id,
                borrower_name=name,
                received_at=payment.received_at,
                amount_received=payment.amount_received,
                payment_method=payment.payment_method,
                medium=PaymentMedium(item.medium),
                cash_amount=item.expected_amount,
                accounting_amount=item.accounting_amount,
                reviews=review_history.get(item.payment_id, []),
                issue=(
                    "Existe una reversión posterior a la presentación."
                    if changed
                    else "Pago reclasificado como electrónico; no integra el efectivo."
                    if item.medium == PaymentMedium.ELECTRONIC
                    else None
                ),
            )
        )
    deliveries = db.scalars(
        select(CashSettlementDelivery)
        .where(CashSettlementDelivery.settlement_id == settlement.id)
        .order_by(CashSettlementDelivery.created_at, CashSettlementDelivery.id)
    ).all()
    user_ids = {delivery.registered_by_user_id for delivery in deliveries}
    if settlement.confirmed_by_user_id is not None:
        user_ids.add(settlement.confirmed_by_user_id)
    names = {
        row.id: row.full_name or row.email
        for row in db.execute(
            select(UserAccount.id, UserAccount.full_name, UserAccount.email).where(
                UserAccount.lender_id == settlement.lender_id,
                UserAccount.id.in_(user_ids),
            )
        ).all()
    }
    if user_ids - names.keys():
        raise HTTPException(409, "No se pudieron identificar los usuarios del arqueo.")
    return CashSettlementDetail(
        **summary.model_dump(),
        confirmed_by_name=names[settlement.confirmed_by_user_id]
        if settlement.confirmed_by_user_id is not None
        else None,
        payments=details,
        payments_page=page,
        payments_page_size=page_size,
        deliveries=[
            CashDeliveryItem(
                id=d.id,
                amount=d.amount,
                registered_by_user_id=d.registered_by_user_id,
                registered_by_name=names[d.registered_by_user_id],
                created_at=d.created_at,
            )
            for d in deliveries
        ],
    )


def add_delivery(
    db: Session, actor: CurrentUser, settlement_id: UUID, payload: CashDeliveryCreate
) -> CashSettlementDetail:
    _collector(actor)
    settlement = _settlement(db, actor, settlement_id, lock=True)
    _lock_request_id(db, payload.request_id, 2)
    existing = db.get(CashSettlementDelivery, payload.request_id)
    if existing is not None:
        if (
            existing.settlement_id != settlement.id
            or existing.registered_by_user_id != actor.user_id
            or existing.amount != payload.amount
        ):
            raise HTTPException(409, "La solicitud ya fue utilizada con otros datos.")
        return settlement_detail(db, actor, settlement.id)
    if settlement.status != "SUBMITTED":
        raise HTTPException(409, "Solo se pueden registrar entregas en un arqueo presentado.")
    delivery = CashSettlementDelivery(
        id=payload.request_id,
        settlement_id=settlement.id,
        amount=payload.amount,
        registered_by_user_id=actor.user_id,
    )
    db.add(delivery)
    db.flush()
    record_event(
        db,
        action="CASH_DELIVERY_REGISTERED",
        entity_type="cash_settlement",
        actor=actor,
        entity_id=settlement.id,
        after={"delivery_id": str(delivery.id), "amount": str(delivery.amount)},
    )
    db.commit()
    return settlement_detail(db, actor, settlement.id)


def observe_settlement(
    db: Session, actor: CurrentUser, settlement_id: UUID, payload: CashObservation
) -> CashSettlementDetail:
    _owner(actor)
    settlement = _settlement(db, actor, settlement_id, lock=True)
    if settlement.collector_user_id == actor.user_id:
        raise HTTPException(403, "No puede verificar su propia rendición.")
    if settlement.status != "SUBMITTED":
        raise HTTPException(409, "El arqueo no está pendiente de revisión.")
    settlement.status = "OBSERVED"
    settlement.observation = payload.observation
    record_event(
        db,
        action="CASH_SETTLEMENT_OBSERVED",
        entity_type="cash_settlement",
        actor=actor,
        entity_id=settlement.id,
        reason=payload.observation,
    )
    db.commit()
    return settlement_detail(db, actor, settlement.id)


def _locked_items(
    db: Session, settlement: CashSettlement
) -> tuple[list[CashSettlementItem], list[tuple[Payment, str]], dict[UUID, list[PaymentReversal]]]:
    items = list(
        db.scalars(
            select(CashSettlementItem)
            .where(CashSettlementItem.settlement_id == settlement.id)
            .order_by(CashSettlementItem.payment_id)
        ).all()
    )
    ids = [item.payment_id for item in items]
    loan_ids = set(db.scalars(select(Payment.loan_id).where(Payment.id.in_(ids))).all())
    _lock_loans(db, settlement.lender_id, loan_ids)
    rows = _payments(db, settlement.lender_id, ids, lock=True)
    return items, rows, _reversals(db, ids)


def resubmit_settlement(
    db: Session, actor: CurrentUser, settlement_id: UUID, payload: CashResubmission
) -> CashSettlementDetail:
    _collector(actor)
    settlement = _settlement(db, actor, settlement_id, lock=True)
    if settlement.status != "OBSERVED":
        raise HTTPException(409, "Solo se pueden corregir arqueos observados.")
    items, rows, reversals = _locked_items(db, settlement)
    preview_result, _ = _preview(db, settlement.lender_id, rows)
    if preview_result.expected_amount is None:
        raise HTTPException(409, "Hay pagos que requieren revisión del prestamista.")
    delivered = db.scalar(
        select(func.coalesce(func.sum(CashSettlementDelivery.amount), ZERO)).where(
            CashSettlementDelivery.settlement_id == settlement.id
        )
    )
    assert delivered is not None
    if delivered < preview_result.expected_amount and not (
        payload.shortfall_justification and payload.shortfall_justification.strip()
    ):
        raise HTTPException(422, "La justificación del faltante es obligatoria.")
    updated = {item.payment_id: item for item in preview_result.payments}
    previous = [
        {
            "payment_id": str(item.payment_id),
            "medium": item.medium,
            "amount": str(item.expected_amount),
            "accounting_amount": str(item.accounting_amount),
            "reversal_ids": item.reversal_ids,
        }
        for item in items
    ]
    for item in items:
        current = updated[item.payment_id]
        assert current.cash_amount is not None and current.accounting_amount is not None
        assert current.medium is not None
        item.medium = current.medium.value
        item.expected_amount = current.cash_amount
        item.accounting_amount = current.accounting_amount
        item.reversal_ids = [str(r.id) for r in reversals.get(item.payment_id, [])]
    old_justification = settlement.shortfall_justification
    if payload.shortfall_justification:
        settlement.shortfall_justification = payload.shortfall_justification
    settlement.expected_amount = preview_result.expected_amount
    settlement.status = "SUBMITTED"
    record_event(
        db,
        action="CASH_SETTLEMENT_RESUBMITTED",
        entity_type="cash_settlement",
        actor=actor,
        entity_id=settlement.id,
        before={"items": previous, "shortfall_justification": old_justification},
        after={
            "expected": str(settlement.expected_amount),
            "shortfall_justification": settlement.shortfall_justification,
            "items": [
                {
                    "payment_id": str(item.payment_id),
                    "medium": item.medium,
                    "amount": str(item.expected_amount),
                    "accounting_amount": str(item.accounting_amount),
                    "reversal_ids": item.reversal_ids,
                }
                for item in items
            ],
        },
    )
    db.commit()
    return settlement_detail(db, actor, settlement.id)


def confirm_settlement(
    db: Session, actor: CurrentUser, settlement_id: UUID
) -> CashSettlementDetail:
    _owner(actor)
    settlement = _settlement(db, actor, settlement_id, lock=True)
    if settlement.collector_user_id == actor.user_id:
        raise HTTPException(403, "No puede confirmar su propia rendición.")
    if settlement.status != "SUBMITTED":
        raise HTTPException(409, "El arqueo no está pendiente de confirmación.")
    items, _, reversals = _locked_items(db, settlement)
    if any(
        set(item.reversal_ids) != {str(r.id) for r in reversals.get(item.payment_id, [])}
        for item in items
    ):
        raise HTTPException(409, "Hay reversiones posteriores. Observe y corrija el arqueo.")
    deliveries = db.scalars(
        select(CashSettlementDelivery).where(CashSettlementDelivery.settlement_id == settlement.id)
    ).all()
    totals = reconcile_deliveries(
        settlement.expected_amount, [CashDelivery(item.id, item.amount) for item in deliveries]
    )
    try:
        validate_confirmation(totals)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    settlement.status = "CONFIRMED"
    settlement.confirmed_by_user_id = actor.user_id
    settlement.confirmed_at = _now()
    record_event(
        db,
        action="CASH_SETTLEMENT_CONFIRMED",
        entity_type="cash_settlement",
        actor=actor,
        entity_id=settlement.id,
        after={"delivered": str(totals.delivered), "difference": str(totals.difference)},
    )
    db.commit()
    return settlement_detail(db, actor, settlement.id)
