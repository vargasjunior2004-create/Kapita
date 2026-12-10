"""Transactional payment, credit, condonation and reversal operations."""

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import (
    Borrower,
    BorrowerCreditBalance,
    BorrowerCreditTransaction,
)
from app.db.models.condonation import Condonation
from app.db.models.enums import (
    AllocationStatus,
    CondonationStatus,
    CreditTransactionType,
    ExcessConfirmationSource,
    ExcessResolutionType,
    InstallmentStatus,
    LoanStatus,
    PaymentStatus,
    ReversalStatus,
    RoleCode,
)
from app.db.models.loan import Installment, Loan, LoanScheduleVersion
from app.db.models.payment import (
    Payment,
    PaymentAllocation,
    PaymentExcessResolution,
    PaymentReversal,
    ReversalAllocation,
)
from app.schemas.payments import (
    AllocationSummary,
    CondonationCreate,
    CondonationSummary,
    CreditApplicationCreate,
    CreditApplicationSummary,
    CreditBalanceSummary,
    ExcessResolutionSummary,
    PaymentCreate,
    PaymentSummary,
    ReversalCreate,
    ReversalDecision,
    ReversalSummary,
)
from app.services.audit import record_event
from app.services.authorization import (
    ensure_borrower_loan_access,
    ensure_collector_borrower_access,
    ensure_collector_loan_access,
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _tenant_id(actor: CurrentUser) -> UUID:
    if actor.lender_id is None or not (actor.is_lender_owner or RoleCode.COLLECTOR in actor.roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para operaciones financieras.",
        )
    return actor.lender_id


def _require_owner(actor: CurrentUser) -> UUID:
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede autorizar esta operación.",
        )
    return actor.lender_id


def _tenant_loan(
    db: Session,
    loan_id: UUID,
    lender_id: UUID,
    *,
    for_update: bool = False,
) -> Loan:
    statement = select(Loan).where(Loan.id == loan_id)
    if for_update:
        statement = statement.with_for_update()
    loan = db.scalar(statement)
    if loan is None or loan.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Préstamo no encontrado.",
        )
    return loan


def _authorize_loan(db: Session, actor: CurrentUser, loan: Loan) -> None:
    if actor.is_lender_owner:
        return
    ensure_collector_loan_access(
        db,
        actor,
        loan_id=loan.id,
        loan_lender_id=loan.lender_id,
    )


def _current_installments(
    db: Session,
    loan: Loan,
    *,
    from_number: int | None = None,
    for_update: bool = False,
) -> list[Installment]:
    if loan.current_schedule_version_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El préstamo no tiene un cronograma vigente.",
        )
    statement = (
        select(Installment, LoanScheduleVersion.version_number)
        .join(
            LoanScheduleVersion,
            LoanScheduleVersion.id == Installment.schedule_version_id,
        )
        .where(Installment.loan_id == loan.id)
        .order_by(
            Installment.installment_number,
            LoanScheduleVersion.version_number.desc(),
        )
    )
    if for_update:
        statement = statement.with_for_update(of=Installment)
    rows = db.execute(statement).all()
    latest_by_number: dict[int, Installment] = {}
    for installment, _version_number in rows:
        latest_by_number.setdefault(installment.installment_number, installment)
    installments = list(latest_by_number.values())
    if from_number is not None:
        installments = [item for item in installments if item.installment_number >= from_number]
    return installments


def _current_installment(
    db: Session,
    loan: Loan,
    installment_id: UUID,
    *,
    for_update: bool = False,
) -> Installment:
    for installment in _current_installments(db, loan, for_update=for_update):
        if installment.id == installment_id and installment.lender_id == loan.lender_id:
            return installment
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Cuota no encontrada en el cronograma vigente.",
    )


def _split_amount(
    amount: Decimal,
    principal_balance: Decimal,
    interest_balance: Decimal,
) -> tuple[Decimal, Decimal]:
    """Split an amount proportionally, conserving cents and component limits."""
    total_balance = principal_balance + interest_balance
    if amount <= ZERO or amount > total_balance:
        raise ValueError("El importe debe estar entre cero y el saldo pendiente.")
    if amount == total_balance:
        return principal_balance, interest_balance
    if principal_balance == ZERO:
        return ZERO, amount
    if interest_balance == ZERO:
        return amount, ZERO

    principal = (amount * principal_balance / total_balance).quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )
    principal = min(principal, principal_balance)
    interest = amount - principal
    if interest > interest_balance:
        interest = interest_balance
        principal = amount - interest
    if principal > principal_balance:
        principal = principal_balance
        interest = amount - principal
    return principal, interest


def _set_installment_status(installment: Installment) -> None:
    installment.total_balance = installment.principal_balance + installment.interest_balance
    if installment.total_balance == ZERO:
        if installment.principal_condoned + installment.interest_condoned > ZERO:
            installment.status = InstallmentStatus.LIQUIDADA_POR_CONDONACION
        else:
            installment.status = InstallmentStatus.PAGADA
    elif installment.principal_paid + installment.interest_paid > ZERO:
        installment.status = InstallmentStatus.PARCIAL
    elif (installment.adjusted_due_date or installment.scheduled_due_date) < date.today():
        installment.status = InstallmentStatus.VENCIDA
    else:
        installment.status = InstallmentStatus.PENDIENTE


def _set_loan_status(db: Session, loan: Loan) -> None:
    installments = _current_installments(db, loan)
    if installments and all(item.total_balance == ZERO for item in installments):
        loan.status = LoanStatus.CERRADO
    elif any(
        item.total_balance > ZERO
        and (item.adjusted_due_date or item.scheduled_due_date) < date.today()
        for item in installments
    ):
        loan.status = LoanStatus.ATRASADO
    else:
        loan.status = LoanStatus.ACTIVO


def _locked_borrower(db: Session, loan: Loan) -> Borrower:
    borrower = db.scalar(
        select(Borrower)
        .where(
            Borrower.id == loan.borrower_id,
            Borrower.lender_id == loan.lender_id,
        )
        .with_for_update()
    )
    if borrower is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El prestatario asociado al préstamo no está disponible.",
        )
    return borrower


def _credit_balance(
    db: Session,
    *,
    lender_id: UUID,
    borrower_id: UUID,
    for_update: bool = True,
) -> BorrowerCreditBalance:
    statement = select(BorrowerCreditBalance).where(
        BorrowerCreditBalance.lender_id == lender_id,
        BorrowerCreditBalance.borrower_id == borrower_id,
    )
    if for_update:
        statement = statement.with_for_update()
    balance = db.scalar(statement)
    if balance is None:
        balance = BorrowerCreditBalance(
            lender_id=lender_id,
            borrower_id=borrower_id,
            currency="BOB",
            available_balance=ZERO,
        )
        db.add(balance)
        db.flush()
    return balance


def _add_credit(
    db: Session,
    *,
    balance: BorrowerCreditBalance,
    payment_id: UUID,
    amount: Decimal,
    actor: CurrentUser,
) -> None:
    if amount <= ZERO:
        return
    balance.available_balance += amount
    db.add(
        BorrowerCreditTransaction(
            credit_balance_id=balance.id,
            lender_id=balance.lender_id,
            type=CreditTransactionType.CREDIT_FROM_EXCESS,
            amount=amount,
            payment_id=payment_id,
            responsible_user_id=actor.user_id,
            reason="Excedente de pago mantenido como saldo a favor.",
        )
    )


def _payment_summary(db: Session, payment: Payment) -> PaymentSummary:
    allocations = db.scalars(
        select(PaymentAllocation)
        .join(Installment, Installment.id == PaymentAllocation.installment_id)
        .where(PaymentAllocation.payment_id == payment.id)
        .order_by(Installment.installment_number, PaymentAllocation.id)
    ).all()
    reversals = db.scalars(
        select(PaymentReversal)
        .where(PaymentReversal.payment_id == payment.id)
        .order_by(PaymentReversal.requested_at, PaymentReversal.id)
    ).all()
    excess = db.scalar(
        select(PaymentExcessResolution).where(PaymentExcessResolution.payment_id == payment.id)
    )
    return PaymentSummary(
        id=payment.id,
        loan_id=payment.loan_id,
        borrower_id=payment.borrower_id,
        amount_received=payment.amount_received,
        payment_method=payment.payment_method,
        received_at=payment.received_at,
        status=payment.status,
        notes=payment.notes,
        allocations=[
            AllocationSummary(
                id=item.id,
                installment_id=item.installment_id,
                amount_total=item.amount_total,
                principal_amount=item.principal_amount,
                interest_amount=item.interest_amount,
                status=item.status.value,
            )
            for item in allocations
        ],
        reversals=[_reversal_summary(db, item) for item in reversals],
        excess_resolution=(
            ExcessResolutionSummary.model_validate(excess) if excess is not None else None
        ),
    )


def _reversal_summary(db: Session, reversal: PaymentReversal) -> ReversalSummary:
    return ReversalSummary(
        id=reversal.id,
        amount_reversed=reversal.amount_reversed,
        reason=reversal.reason,
        status=reversal.status,
        requested_by_user_id=reversal.requested_by_user_id,
        authorized_by_user_id=reversal.authorized_by_user_id,
        requested_at=reversal.requested_at,
        authorized_at=reversal.authorized_at,
        applied_at=reversal.applied_at,
        dependent_operations=_has_dependent_operations(db, reversal.payment_id),
    )


def _has_dependent_operations(db: Session, payment_id: UUID) -> bool:
    payment = db.get(Payment, payment_id)
    if payment is None:
        return False
    later_payment = db.scalar(
        select(Payment.id)
        .where(
            Payment.loan_id == payment.loan_id,
            Payment.id != payment.id,
            Payment.received_at > payment.received_at,
        )
        .limit(1)
    )
    if later_payment is not None:
        return True
    later_condonation = db.scalar(
        select(Condonation.id)
        .where(
            Condonation.loan_id == payment.loan_id,
            Condonation.created_at > payment.received_at,
            Condonation.status == CondonationStatus.APLICADA,
        )
        .limit(1)
    )
    if later_condonation is not None:
        return True
    later_credit_application = db.scalar(
        select(BorrowerCreditTransaction.id)
        .where(
            BorrowerCreditTransaction.payment_id == payment.id,
            BorrowerCreditTransaction.type == CreditTransactionType.APPLY_TO_INSTALLMENT,
            BorrowerCreditTransaction.occurred_at > payment.received_at,
        )
        .limit(1)
    )
    return later_credit_application is not None


def _available_credit_for_payment(db: Session, payment_id: UUID) -> Decimal:
    movements = db.execute(
        select(
            BorrowerCreditTransaction.type,
            BorrowerCreditTransaction.amount,
        ).where(BorrowerCreditTransaction.payment_id == payment_id)
    ).all()
    available = ZERO
    for movement_type, amount in movements:
        if movement_type == CreditTransactionType.CREDIT_FROM_EXCESS:
            available += amount
        elif movement_type in {
            CreditTransactionType.APPLY_TO_INSTALLMENT,
            CreditTransactionType.REVERSAL,
        }:
            available -= amount
        elif movement_type == CreditTransactionType.RESTORE_FROM_REVERSAL:
            available += amount
    return max(available, ZERO)


def _reversible_credit_for_payment(db: Session, payment_id: UUID) -> Decimal:
    movements = db.execute(
        select(
            BorrowerCreditTransaction.type,
            BorrowerCreditTransaction.amount,
        ).where(BorrowerCreditTransaction.payment_id == payment_id)
    ).all()
    available = ZERO
    for movement_type, amount in movements:
        if movement_type == CreditTransactionType.CREDIT_FROM_EXCESS:
            available += amount
        elif movement_type == CreditTransactionType.REVERSAL:
            available -= amount
    return max(available, ZERO)


def _available_allocation_amount(db: Session, payment_id: UUID) -> Decimal:
    rows = db.execute(
        select(
            PaymentAllocation,
            func.coalesce(func.sum(ReversalAllocation.amount_total_reversed), ZERO),
        )
        .outerjoin(
            ReversalAllocation,
            ReversalAllocation.payment_allocation_id == PaymentAllocation.id,
        )
        .where(PaymentAllocation.payment_id == payment_id)
        .group_by(PaymentAllocation.id)
    ).all()
    return sum(
        (allocation.amount_total - reversed_amount for allocation, reversed_amount in rows),
        ZERO,
    )


def _reserved_reversal_amount(db: Session, payment_id: UUID) -> Decimal:
    return (
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_reversed), ZERO)).where(
                PaymentReversal.payment_id == payment_id,
                PaymentReversal.status.in_(
                    [
                        ReversalStatus.SOLICITADA,
                        ReversalStatus.APROBADA,
                    ]
                ),
            )
        )
        or ZERO
    )


def _reversal_amount_available(db: Session, payment: Payment) -> Decimal:
    amount = _available_allocation_amount(db, payment.id)
    amount += _reversible_credit_for_payment(db, payment.id)
    amount -= _reserved_reversal_amount(db, payment.id)
    return max(amount, ZERO)


def register_payment(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
    payload: PaymentCreate,
) -> PaymentSummary:
    """Register a payment and its confirmed allocation/credit movements atomically."""
    lender_id = _tenant_id(actor)
    loan = _tenant_loan(db, loan_id, lender_id, for_update=True)
    _authorize_loan(db, actor, loan)
    if loan.status in {LoanStatus.CERRADO, LoanStatus.CANCELADO}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pueden registrar pagos para un préstamo cerrado o cancelado.",
        )
    borrower = _locked_borrower(db, loan)

    if payload.idempotency_key is not None:
        existing = db.scalar(
            select(Payment).where(
                Payment.lender_id == lender_id,
                Payment.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            existing_allocations = db.scalars(
                select(PaymentAllocation).where(PaymentAllocation.payment_id == existing.id)
            ).all()
            existing_resolution = db.scalar(
                select(PaymentExcessResolution).where(
                    PaymentExcessResolution.payment_id == existing.id
                )
            )
            installment_was_selected = any(
                allocation.installment_id == payload.installment_id
                for allocation in existing_allocations
            )
            same_resolution = (
                existing_resolution is None and payload.excess_resolution is None
            ) or (
                existing_resolution is not None
                and payload.excess_resolution == existing_resolution.resolution_type
                and payload.confirmation_source is not None
                and payload.confirmation_source.value == existing_resolution.confirmation_source
            )
            if (
                existing.loan_id != loan.id
                or existing.amount_received != payload.amount_received
                or existing.payment_method != payload.payment_method
                or existing.notes != payload.notes
                or not installment_was_selected
                or not same_resolution
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="La clave de idempotencia ya se utilizó con otros datos.",
                )
            return _payment_summary(db, existing)

    installments = _current_installments(db, loan, for_update=True)
    selected_index = next(
        (index for index, item in enumerate(installments) if item.id == payload.installment_id),
        None,
    )
    if selected_index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cuota no encontrada en el cronograma vigente.",
        )
    selected_installment = installments[selected_index]
    if selected_installment.total_balance <= ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La cuota seleccionada no tiene saldo pendiente.",
        )
    excess_amount = max(
        payload.amount_received - selected_installment.total_balance,
        ZERO,
    )
    if excess_amount > ZERO and payload.excess_resolution is not None:
        if payload.confirmation_source == ExcessConfirmationSource.LENDER_DECISION:
            if not actor.is_lender_owner:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="El cobrador requiere instrucción expresa del prestatario.",
                )
        if payload.confirmation_source is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="La opción de excedente requiere confirmación explícita.",
            )
    elif payload.excess_resolution is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Solo se puede resolver explícitamente un excedente.",
        )

    received_at = payload.received_at or datetime.now(UTC)
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha de recepción debe incluir zona horaria.",
        )
    if received_at > datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha de recepción no puede ser futura.",
        )

    payment = Payment(
        lender_id=lender_id,
        loan_id=loan.id,
        borrower_id=borrower.id,
        registered_by_user_id=actor.user_id,
        idempotency_key=payload.idempotency_key,
        amount_received=payload.amount_received,
        payment_method=payload.payment_method,
        received_at=received_at,
        status=PaymentStatus.REGISTRADO,
        notes=payload.notes,
    )
    db.add(payment)
    db.flush()

    remaining = payload.amount_received
    targets = installments[selected_index:]
    for index, installment in enumerate(targets):
        if remaining <= ZERO:
            break
        if (
            index > 0
            and payload.excess_resolution != ExcessResolutionType.APPLY_TO_NEXT_INSTALLMENTS
        ):
            break
        available = installment.total_balance
        if available <= ZERO:
            continue
        amount = min(remaining, available)
        principal, interest = _split_amount(
            amount,
            installment.principal_balance,
            installment.interest_balance,
        )
        allocation = PaymentAllocation(
            payment_id=payment.id,
            installment_id=installment.id,
            lender_id=lender_id,
            amount_total=amount,
            principal_amount=principal,
            interest_amount=interest,
            status=AllocationStatus.VIGENTE,
        )
        db.add(allocation)
        installment.principal_paid += principal
        installment.interest_paid += interest
        installment.principal_balance -= principal
        installment.interest_balance -= interest
        _set_installment_status(installment)
        remaining -= amount

    if remaining > ZERO:
        balance = _credit_balance(
            db,
            lender_id=lender_id,
            borrower_id=borrower.id,
        )
        _add_credit(
            db,
            balance=balance,
            payment_id=payment.id,
            amount=remaining,
            actor=actor,
        )

    if excess_amount > ZERO and payload.excess_resolution is not None:
        confirmation_source = payload.confirmation_source
        if confirmation_source is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="La opción de excedente requiere confirmación explícita.",
            )
        db.add(
            PaymentExcessResolution(
                payment_id=payment.id,
                lender_id=lender_id,
                excess_amount=excess_amount,
                resolution_type=payload.excess_resolution,
                confirmed_by_user_id=actor.user_id,
                confirmation_source=confirmation_source.value,
                confirmed_at=datetime.now(UTC),
            )
        )

    _set_loan_status(db, loan)
    db.flush()
    record_event(
        db,
        action="PAYMENT_REGISTERED",
        entity_type="payment",
        actor=actor,
        lender_id=lender_id,
        entity_id=payment.id,
        after={
            "loan_id": str(loan.id),
            "amount_received": str(payment.amount_received),
            "allocation_total": str(payment.amount_received - remaining),
            "credit_amount": str(remaining),
            "status": payment.status.value,
        },
    )
    if excess_amount > ZERO:
        record_event(
            db,
            action="PAYMENT_EXCESS_RESOLVED",
            entity_type="payment",
            actor=actor,
            lender_id=lender_id,
            entity_id=payment.id,
            after={
                "excess_amount": str(excess_amount),
                "resolution": (
                    payload.excess_resolution.value
                    if payload.excess_resolution is not None
                    else ExcessResolutionType.KEEP_AS_CREDIT_BALANCE.value
                ),
                "confirmation_source": (
                    payload.confirmation_source.value
                    if payload.confirmation_source is not None
                    else "NO_CONFIRMATION_CREDIT"
                ),
            },
        )
    db.commit()
    db.refresh(payment)
    return _payment_summary(db, payment)


def list_loan_payments(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
) -> list[PaymentSummary]:
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar pagos.",
        )
    loan = _tenant_loan(db, loan_id, lender_id)
    if actor.is_lender_owner:
        pass
    elif RoleCode.COLLECTOR in actor.roles:
        ensure_collector_loan_access(
            db,
            actor,
            loan_id=loan.id,
            loan_lender_id=loan.lender_id,
        )
    elif RoleCode.BORROWER in actor.roles:
        ensure_borrower_loan_access(
            db,
            actor,
            borrower_id=loan.borrower_id,
            borrower_lender_id=loan.lender_id,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar pagos.",
        )
    statement = select(Payment).where(Payment.loan_id == loan.id, Payment.lender_id == lender_id)
    if not actor.is_lender_owner and RoleCode.COLLECTOR in actor.roles:
        statement = statement.where(Payment.registered_by_user_id == actor.user_id)
    payments = db.scalars(statement.order_by(Payment.received_at.desc(), Payment.id.desc())).all()
    return [_payment_summary(db, item) for item in payments]


def get_payment(
    db: Session,
    actor: CurrentUser,
    payment_id: UUID,
) -> PaymentSummary:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pago no encontrado.",
        )
    if (
        not actor.is_lender_owner
        and RoleCode.COLLECTOR in actor.roles
        and payment.registered_by_user_id != actor.user_id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pago no encontrado.")
    for item in list_loan_payments(db, actor, payment.loan_id):
        if item.id == payment.id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pago no encontrado.")


def _condonation_summary(condonation: Condonation) -> CondonationSummary:
    return CondonationSummary.model_validate(condonation)


def _validate_condonation_amounts(
    condonation: CondonationCreate,
    installment: Installment,
) -> None:
    if (
        condonation.principal_amount > installment.principal_balance
        or condonation.interest_amount > installment.interest_balance
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La condonación supera el saldo pendiente del componente.",
        )


def _apply_condonation(
    db: Session,
    *,
    condonation: Condonation,
    installment: Installment,
    actor: CurrentUser,
    reason: str,
) -> None:
    if (
        condonation.principal_amount > installment.principal_balance
        or condonation.interest_amount > installment.interest_balance
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El saldo cambió y ya no permite aplicar la condonación solicitada.",
        )
    installment.principal_condoned += condonation.principal_amount
    installment.interest_condoned += condonation.interest_amount
    installment.principal_balance -= condonation.principal_amount
    installment.interest_balance -= condonation.interest_amount
    _set_installment_status(installment)
    condonation.status = CondonationStatus.APLICADA
    condonation.authorized_by_user_id = actor.user_id
    record_event(
        db,
        action="CONDONATION_APPLIED",
        entity_type="condonation",
        actor=actor,
        lender_id=condonation.lender_id,
        entity_id=condonation.id,
        after={
            "loan_id": str(condonation.loan_id),
            "installment_id": str(condonation.installment_id),
            "principal_amount": str(condonation.principal_amount),
            "interest_amount": str(condonation.interest_amount),
            "total_amount": str(condonation.total_amount),
            "status": condonation.status.value,
        },
        reason=reason,
    )


def create_condonation(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
    payload: CondonationCreate,
) -> CondonationSummary:
    lender_id = _tenant_id(actor)
    loan = _tenant_loan(db, loan_id, lender_id, for_update=True)
    _authorize_loan(db, actor, loan)
    installment = _current_installment(
        db,
        loan,
        payload.installment_id,
        for_update=True,
    )
    _validate_condonation_amounts(payload, installment)
    condonation = Condonation(
        lender_id=lender_id,
        loan_id=loan.id,
        installment_id=installment.id,
        requested_by_user_id=actor.user_id,
        principal_amount=payload.principal_amount,
        interest_amount=payload.interest_amount,
        total_amount=payload.principal_amount + payload.interest_amount,
        reason=payload.reason,
        status=CondonationStatus.SOLICITADA,
    )
    db.add(condonation)
    db.flush()
    record_event(
        db,
        action="CONDONATION_REQUESTED",
        entity_type="condonation",
        actor=actor,
        lender_id=lender_id,
        entity_id=condonation.id,
        after={
            "loan_id": str(loan.id),
            "installment_id": str(installment.id),
            "principal_amount": str(condonation.principal_amount),
            "interest_amount": str(condonation.interest_amount),
            "total_amount": str(condonation.total_amount),
        },
        reason=payload.reason,
    )
    if actor.is_lender_owner:
        _apply_condonation(
            db,
            condonation=condonation,
            installment=installment,
            actor=actor,
            reason=payload.reason,
        )
        _set_loan_status(db, loan)
    db.commit()
    db.refresh(condonation)
    return _condonation_summary(condonation)


def list_loan_condonations(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
) -> list[CondonationSummary]:
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar condonaciones.",
        )
    loan = _tenant_loan(db, loan_id, lender_id)
    if actor.is_lender_owner:
        pass
    elif RoleCode.COLLECTOR in actor.roles:
        ensure_collector_loan_access(
            db,
            actor,
            loan_id=loan.id,
            loan_lender_id=loan.lender_id,
        )
    elif RoleCode.BORROWER in actor.roles:
        ensure_borrower_loan_access(
            db,
            actor,
            borrower_id=loan.borrower_id,
            borrower_lender_id=loan.lender_id,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar condonaciones.",
        )
    statement = select(Condonation).where(
        Condonation.loan_id == loan.id, Condonation.lender_id == lender_id
    )
    if not actor.is_lender_owner and RoleCode.COLLECTOR in actor.roles:
        statement = statement.where(Condonation.requested_by_user_id == actor.user_id)
    rows = db.scalars(statement.order_by(Condonation.created_at, Condonation.id)).all()
    return [_condonation_summary(item) for item in rows]


def decide_condonation(
    db: Session,
    actor: CurrentUser,
    condonation_id: UUID,
    *,
    approved: bool,
    reason: str | None,
) -> CondonationSummary:
    lender_id = _require_owner(actor)
    condonation = db.get(Condonation, condonation_id)
    if condonation is None or condonation.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Solicitud de condonación no encontrada.",
        )
    loan = _tenant_loan(db, condonation.loan_id, lender_id, for_update=True)
    condonation = db.scalar(
        select(Condonation).where(Condonation.id == condonation_id).with_for_update()
    )
    if condonation is None or condonation.status != CondonationStatus.SOLICITADA:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La solicitud ya fue resuelta.",
        )
    installment = _current_installment(
        db,
        loan,
        condonation.installment_id,
        for_update=True,
    )
    if approved:
        request = CondonationCreate(
            installment_id=installment.id,
            principal_amount=condonation.principal_amount,
            interest_amount=condonation.interest_amount,
            reason=condonation.reason,
        )
        _validate_condonation_amounts(request, installment)
        _apply_condonation(
            db,
            condonation=condonation,
            installment=installment,
            actor=actor,
            reason=reason or condonation.reason,
        )
        _set_loan_status(db, loan)
    else:
        condonation.status = CondonationStatus.RECHAZADA
        condonation.authorized_by_user_id = actor.user_id
        record_event(
            db,
            action="CONDONATION_REJECTED",
            entity_type="condonation",
            actor=actor,
            lender_id=lender_id,
            entity_id=condonation.id,
            after={"status": condonation.status.value},
            reason=reason or "Solicitud rechazada por el prestamista.",
        )
    db.commit()
    db.refresh(condonation)
    return _condonation_summary(condonation)


def _reversal_dependencies(db: Session, payment: Payment) -> bool:
    return _has_dependent_operations(db, payment.id)


def _apply_reversal(
    db: Session,
    *,
    reversal: PaymentReversal,
    payment: Payment,
    actor: CurrentUser,
    lender_id: UUID,
) -> None:
    remaining = reversal.amount_reversed
    payment_status_before = payment.status.value
    credit_balance = db.scalar(
        select(BorrowerCreditBalance)
        .where(
            BorrowerCreditBalance.lender_id == lender_id,
            BorrowerCreditBalance.borrower_id == payment.borrower_id,
        )
        .with_for_update()
    )
    reserved_without_current = max(
        _reserved_reversal_amount(db, payment.id) - reversal.amount_reversed,
        ZERO,
    )
    currently_available = (
        _available_allocation_amount(db, payment.id)
        + _reversible_credit_for_payment(db, payment.id)
        - reserved_without_current
    )
    if reversal.amount_reversed > currently_available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El importe ya no está disponible para reversión.",
        )
    allocations = db.scalars(
        select(PaymentAllocation)
        .join(Installment, Installment.id == PaymentAllocation.installment_id)
        .where(PaymentAllocation.payment_id == payment.id)
        .order_by(Installment.installment_number, PaymentAllocation.id)
        .with_for_update()
    ).all()
    for allocation in allocations:
        if remaining <= ZERO:
            break
        reversed_rows = db.execute(
            select(
                func.coalesce(func.sum(ReversalAllocation.amount_total_reversed), ZERO),
                func.coalesce(func.sum(ReversalAllocation.principal_reversed), ZERO),
                func.coalesce(func.sum(ReversalAllocation.interest_reversed), ZERO),
            ).where(ReversalAllocation.payment_allocation_id == allocation.id)
        ).one()
        reversed_total, reversed_principal, reversed_interest = reversed_rows
        available_total = allocation.amount_total - reversed_total
        if available_total <= ZERO:
            continue
        amount = min(remaining, available_total)
        available_principal = allocation.principal_amount - reversed_principal
        available_interest = allocation.interest_amount - reversed_interest
        principal, interest = _split_amount(
            amount,
            available_principal,
            available_interest,
        )
        db.add(
            ReversalAllocation(
                reversal_id=reversal.id,
                payment_allocation_id=allocation.id,
                amount_total_reversed=amount,
                principal_reversed=principal,
                interest_reversed=interest,
            )
        )
        installment = db.scalar(
            select(Installment).where(Installment.id == allocation.installment_id).with_for_update()
        )
        if installment is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="La cuota asociada a la asignación no está disponible.",
            )
        installment.principal_paid -= principal
        installment.interest_paid -= interest
        installment.principal_balance += principal
        installment.interest_balance += interest
        _set_installment_status(installment)
        remaining -= amount

        total_reversed = reversed_total + amount
        if total_reversed == allocation.amount_total:
            allocation.status = AllocationStatus.REVERTIDA_TOTAL
        elif total_reversed > ZERO:
            allocation.status = AllocationStatus.REVERTIDA_PARCIAL

    if remaining > ZERO:
        if credit_balance is None:
            credit_balance = _credit_balance(
                db,
                lender_id=lender_id,
                borrower_id=payment.borrower_id,
            )
        spendable_credit = _available_credit_for_payment(db, payment.id)
        amount_to_restore = max(remaining - spendable_credit, ZERO)
        if amount_to_restore > ZERO:
            applications = db.scalars(
                select(BorrowerCreditTransaction)
                .where(
                    BorrowerCreditTransaction.payment_id == payment.id,
                    BorrowerCreditTransaction.type == CreditTransactionType.APPLY_TO_INSTALLMENT,
                )
                .order_by(
                    BorrowerCreditTransaction.occurred_at.desc(),
                    BorrowerCreditTransaction.id.desc(),
                )
                .with_for_update()
            ).all()
            for application in applications:
                if amount_to_restore <= ZERO:
                    break
                restored = db.execute(
                    select(
                        func.coalesce(
                            func.sum(BorrowerCreditTransaction.amount),
                            ZERO,
                        ),
                        func.coalesce(
                            func.sum(BorrowerCreditTransaction.principal_amount),
                            ZERO,
                        ),
                        func.coalesce(
                            func.sum(BorrowerCreditTransaction.interest_amount),
                            ZERO,
                        ),
                    ).where(
                        BorrowerCreditTransaction.related_credit_transaction_id == application.id,
                        BorrowerCreditTransaction.type
                        == CreditTransactionType.RESTORE_FROM_REVERSAL,
                    )
                ).one()
                restored_total, restored_principal, restored_interest = restored
                application_available = application.amount - restored_total
                if application_available <= ZERO:
                    continue
                restore_amount = min(amount_to_restore, application_available)
                principal, interest = _split_amount(
                    restore_amount,
                    application.principal_amount - restored_principal,
                    application.interest_amount - restored_interest,
                )
                installment = db.scalar(
                    select(Installment)
                    .where(Installment.id == application.installment_id)
                    .with_for_update()
                )
                if installment is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="La cuota de la aplicación de crédito no está disponible.",
                    )
                installment.principal_paid -= principal
                installment.interest_paid -= interest
                installment.principal_balance += principal
                installment.interest_balance += interest
                _set_installment_status(installment)
                credit_balance.available_balance += restore_amount
                db.add(
                    BorrowerCreditTransaction(
                        credit_balance_id=credit_balance.id,
                        lender_id=lender_id,
                        type=CreditTransactionType.RESTORE_FROM_REVERSAL,
                        amount=restore_amount,
                        payment_id=payment.id,
                        installment_id=installment.id,
                        reversal_id=reversal.id,
                        related_credit_transaction_id=application.id,
                        principal_amount=principal,
                        interest_amount=interest,
                        responsible_user_id=actor.user_id,
                        reason="Restitución de aplicación de crédito por reversión.",
                    )
                )
                amount_to_restore -= restore_amount
            if amount_to_restore > ZERO:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="No se pudo reconstruir el crédito aplicado para la reversión.",
                )
        if credit_balance.available_balance < remaining:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El saldo a favor disponible no alcanza para la reversión.",
            )
        credit_balance.available_balance -= remaining
        db.add(
            BorrowerCreditTransaction(
                credit_balance_id=credit_balance.id,
                lender_id=lender_id,
                type=CreditTransactionType.REVERSAL,
                amount=remaining,
                payment_id=payment.id,
                reversal_id=reversal.id,
                responsible_user_id=actor.user_id,
                reason="Reversión del excedente de pago.",
            )
        )

    reversal.status = ReversalStatus.APLICADA
    reversal.authorized_by_user_id = actor.user_id
    reversal.authorized_at = datetime.now(UTC)
    reversal.applied_at = reversal.authorized_at
    db.flush()
    reversed_total = (
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_reversed), ZERO)).where(
                PaymentReversal.payment_id == payment.id,
                PaymentReversal.status == ReversalStatus.APLICADA,
            )
        )
        or ZERO
    )
    payment.status = (
        PaymentStatus.REVERTIDO_TOTAL
        if reversed_total >= payment.amount_received
        else PaymentStatus.REVERTIDO_PARCIAL
    )

    loan = _tenant_loan(db, payment.loan_id, lender_id, for_update=True)
    _set_loan_status(db, loan)
    record_event(
        db,
        action="PAYMENT_REVERSAL_APPLIED",
        entity_type="payment_reversal",
        actor=actor,
        lender_id=lender_id,
        entity_id=reversal.id,
        before={"payment_status": payment_status_before},
        after={
            "payment_id": str(payment.id),
            "amount_reversed": str(reversal.amount_reversed),
            "status": reversal.status.value,
        },
        reason=reversal.reason,
    )


def create_reversal(
    db: Session,
    actor: CurrentUser,
    payment_id: UUID,
    payload: ReversalCreate,
) -> ReversalSummary:
    lender_id = _tenant_id(actor)
    payment = db.get(Payment, payment_id)
    if payment is None or payment.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pago no encontrado.",
        )
    loan = _tenant_loan(db, payment.loan_id, lender_id, for_update=True)
    _authorize_loan(db, actor, loan)
    if (
        not actor.is_lender_owner
        and RoleCode.COLLECTOR in actor.roles
        and payment.registered_by_user_id != actor.user_id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pago no encontrado.")
    payment = db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pago no encontrado.",
        )
    available = _reversal_amount_available(db, payment)
    if payload.amount_reversed > available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El importe supera el saldo del pago disponible para reversión.",
        )
    has_dependents = _reversal_dependencies(db, payment)
    if actor.is_lender_owner and has_dependents and not payload.reviewed_dependents:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Hay operaciones posteriores dependientes; confirma su revisión.",
                "dependent_operations": True,
            },
        )
    reversal = PaymentReversal(
        lender_id=lender_id,
        payment_id=payment.id,
        requested_by_user_id=actor.user_id,
        amount_reversed=payload.amount_reversed,
        reason=payload.reason,
        status=ReversalStatus.SOLICITADA,
    )
    db.add(reversal)
    db.flush()
    record_event(
        db,
        action="PAYMENT_REVERSAL_REQUESTED",
        entity_type="payment_reversal",
        actor=actor,
        lender_id=lender_id,
        entity_id=reversal.id,
        after={
            "payment_id": str(payment.id),
            "amount_reversed": str(reversal.amount_reversed),
            "dependent_operations": has_dependents,
        },
        reason=reversal.reason,
    )
    if actor.is_lender_owner:
        _apply_reversal(
            db,
            reversal=reversal,
            payment=payment,
            actor=actor,
            lender_id=lender_id,
        )
    db.commit()
    db.refresh(reversal)
    return _reversal_summary(db, reversal)


def decide_reversal(
    db: Session,
    actor: CurrentUser,
    reversal_id: UUID,
    payload: ReversalDecision,
) -> ReversalSummary:
    lender_id = _require_owner(actor)
    reversal = db.get(PaymentReversal, reversal_id)
    if reversal is None or reversal.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Solicitud de reversión no encontrada.",
        )
    payment = db.get(Payment, reversal.payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El pago asociado a la solicitud no está disponible.",
        )
    _tenant_loan(db, payment.loan_id, lender_id, for_update=True)
    reversal = db.scalar(
        select(PaymentReversal).where(PaymentReversal.id == reversal_id).with_for_update()
    )
    payment = db.scalar(select(Payment).where(Payment.id == payment.id).with_for_update())
    if reversal is None or payment is None or reversal.status != ReversalStatus.SOLICITADA:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La solicitud ya fue resuelta.",
        )

    if payload.approved:
        has_dependents = _reversal_dependencies(db, payment)
        if has_dependents and not payload.reviewed_dependents:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Hay operaciones posteriores dependientes; confirma su revisión.",
                    "dependent_operations": True,
                },
            )
        reversal.status = ReversalStatus.APROBADA
        _apply_reversal(
            db,
            reversal=reversal,
            payment=payment,
            actor=actor,
            lender_id=lender_id,
        )
    else:
        reversal.status = ReversalStatus.RECHAZADA
        reversal.authorized_by_user_id = actor.user_id
        reversal.authorized_at = datetime.now(UTC)
        record_event(
            db,
            action="PAYMENT_REVERSAL_REJECTED",
            entity_type="payment_reversal",
            actor=actor,
            lender_id=lender_id,
            entity_id=reversal.id,
            after={"status": reversal.status.value},
            reason=payload.reason or "Solicitud rechazada por el prestamista.",
        )
    db.commit()
    db.refresh(reversal)
    return _reversal_summary(db, reversal)


def credit_balance(
    db: Session,
    actor: CurrentUser,
    borrower_id: UUID,
) -> CreditBalanceSummary:
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar saldos a favor.",
        )
    borrower = db.get(Borrower, borrower_id)
    if borrower is None or borrower.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prestatario no encontrado.",
        )
    if actor.is_lender_owner:
        pass
    elif RoleCode.COLLECTOR in actor.roles:
        ensure_collector_borrower_access(
            db,
            actor,
            borrower_id=borrower.id,
            borrower_lender_id=borrower.lender_id,
        )
    elif RoleCode.BORROWER in actor.roles:
        ensure_borrower_loan_access(
            db,
            actor,
            borrower_id=borrower.id,
            borrower_lender_id=borrower.lender_id,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar saldos a favor.",
        )
    balance = db.scalar(
        select(BorrowerCreditBalance).where(
            BorrowerCreditBalance.lender_id == lender_id,
            BorrowerCreditBalance.borrower_id == borrower.id,
        )
    )
    return CreditBalanceSummary(
        borrower_id=borrower.id,
        currency=balance.currency if balance is not None else "BOB",
        available_balance=balance.available_balance if balance is not None else ZERO,
    )


def apply_credit(
    db: Session,
    actor: CurrentUser,
    borrower_id: UUID,
    payload: CreditApplicationCreate,
) -> CreditApplicationSummary:
    lender_id = _tenant_id(actor)
    loan = _tenant_loan(db, payload.loan_id, lender_id, for_update=True)
    _authorize_loan(db, actor, loan)
    if loan.borrower_id != borrower_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El préstamo no pertenece al prestatario indicado.",
        )
    if payload.confirmation_source == ExcessConfirmationSource.LENDER_DECISION:
        if not actor.is_lender_owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="El cobrador requiere instrucción expresa del prestatario.",
            )
    _locked_borrower(db, loan)
    installments = _current_installments(db, loan, for_update=True)
    selected_index = next(
        (index for index, item in enumerate(installments) if item.id == payload.installment_id),
        None,
    )
    if selected_index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cuota no encontrada en el cronograma vigente.",
        )
    targets = installments[selected_index:]
    outstanding = sum((item.total_balance for item in targets), ZERO)
    balance = _credit_balance(
        db,
        lender_id=lender_id,
        borrower_id=borrower_id,
    )
    if payload.amount > balance.available_balance or payload.amount > outstanding:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El saldo a favor o la deuda pendiente no alcanza para aplicar ese importe.",
        )

    origin_rows = db.scalars(
        select(BorrowerCreditTransaction)
        .where(
            BorrowerCreditTransaction.credit_balance_id == balance.id,
            BorrowerCreditTransaction.type == CreditTransactionType.CREDIT_FROM_EXCESS,
        )
        .order_by(BorrowerCreditTransaction.occurred_at, BorrowerCreditTransaction.id)
    ).all()
    origins: list[tuple[UUID, Decimal]] = []
    for origin in origin_rows:
        if origin.payment_id is None:
            continue
        available = _available_credit_for_payment(db, origin.payment_id)
        if available > ZERO:
            origins.append((origin.payment_id, available))
    if sum((amount for _, amount in origins), ZERO) < payload.amount:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Los movimientos disponibles no coinciden con el saldo a favor.",
        )

    amount_remaining = payload.amount
    origin_index = 0
    last_installment = targets[0]
    for installment in targets:
        if amount_remaining <= ZERO:
            break
        installment_remaining = min(amount_remaining, installment.total_balance)
        while installment_remaining > ZERO:
            while origin_index < len(origins) and origins[origin_index][1] <= ZERO:
                origin_index += 1
            if origin_index >= len(origins):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "No hay movimientos de crédito suficientes para completar la aplicación."
                    ),
                )
            origin_payment_id, origin_available = origins[origin_index]
            amount = min(installment_remaining, origin_available)
            principal, interest = _split_amount(
                amount,
                installment.principal_balance,
                installment.interest_balance,
            )
            db.add(
                BorrowerCreditTransaction(
                    credit_balance_id=balance.id,
                    lender_id=lender_id,
                    type=CreditTransactionType.APPLY_TO_INSTALLMENT,
                    amount=amount,
                    payment_id=origin_payment_id,
                    installment_id=installment.id,
                    principal_amount=principal,
                    interest_amount=interest,
                    responsible_user_id=actor.user_id,
                    reason="Aplicación confirmada de saldo a favor.",
                )
            )
            installment.principal_paid += principal
            installment.interest_paid += interest
            installment.principal_balance -= principal
            installment.interest_balance -= interest
            installment_remaining -= amount
            amount_remaining -= amount
            origins[origin_index] = (
                origin_payment_id,
                origin_available - amount,
            )
            balance.available_balance -= amount
            last_installment = installment
        _set_installment_status(installment)

    _set_loan_status(db, loan)
    record_event(
        db,
        action="BORROWER_CREDIT_APPLIED",
        entity_type="borrower_credit_balance",
        actor=actor,
        lender_id=lender_id,
        entity_id=balance.id,
        after={
            "borrower_id": str(borrower_id),
            "loan_id": str(loan.id),
            "installment_id": str(payload.installment_id),
            "applied_amount": str(payload.amount),
            "available_balance": str(balance.available_balance),
            "confirmation_source": payload.confirmation_source.value,
        },
    )
    db.commit()
    return CreditApplicationSummary(
        loan_id=loan.id,
        applied_amount=payload.amount,
        available_balance=balance.available_balance,
        installment_status=last_installment.status,
        loan_status=loan.status,
    )
