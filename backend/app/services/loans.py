"""Loan formalization, schedule generation and frequency versioning."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import Borrower, BorrowerCreditTransaction, BorrowerPortalAccount
from app.db.models.collection import CollectorAssignment
from app.db.models.condonation import Condonation
from app.db.models.enums import (
    BorrowerStatus,
    CollectorAssignmentStatus,
    CondonationStatus,
    CreditTransactionType,
    FrequencyType,
    InstallmentStatus,
    LoanStatus,
    RoleCode,
    ScheduleVersionStatus,
)
from app.db.models.loan import Installment, Loan, LoanOriginalTerms, LoanScheduleVersion
from app.db.models.payment import PaymentAllocation
from app.schemas.loans import (
    InstallmentSummary,
    LoanCreate,
    LoanDetail,
    LoanFrequencyChange,
    LoanPage,
    LoanSummary,
    ScheduleVersionSummary,
)
from app.services.audit import record_event
from app.services.search import apply_text_search
from app.services.authorization import (
    ensure_borrower_loan_access,
    ensure_collector_loan_access,
)
from app.services.calendar import load_calendar
from app.services.financial_engine import (
    FinancialEngineError,
    FlatTerms,
    build_schedule,
    calculate_flat_total_terms,
    normalize_frequency_config,
)


def _require_owner(actor: CurrentUser) -> UUID:
    """Return the owner's tenant or reject the operation."""
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede gestionar préstamos.",
        )
    return actor.lender_id


def _get_tenant_borrower(db: Session, borrower_id: UUID, lender_id: UUID) -> Borrower:
    borrower = db.get(Borrower, borrower_id)
    if borrower is None or borrower.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prestatario no encontrado.",
        )
    return borrower


def _get_tenant_loan(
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


def _loan_summary(loan: Loan, borrower_name: str) -> LoanSummary:
    return LoanSummary(
        id=loan.id,
        lender_id=loan.lender_id,
        borrower_id=loan.borrower_id,
        borrower_name=borrower_name,
        principal_amount=loan.principal_amount,
        total_rate_percent=loan.total_rate_percent,
        interest_total=loan.interest_total,
        total_payable=loan.total_payable,
        term_count=loan.term_count,
        frequency_type=loan.frequency_type,
        frequency_config=loan.frequency_config,
        start_date=loan.start_date,
        disbursement_date=loan.disbursement_date,
        status=loan.status,
        current_schedule_version_id=loan.current_schedule_version_id,
        formalized_at=loan.formalized_at,
        created_at=loan.created_at,
        updated_at=loan.updated_at,
    )


def _visible_loans_statement(
    actor: CurrentUser,
    *,
    borrower_id: UUID | None = None,
    loan_status: LoanStatus | None = None,
    search: str | None = None,
) -> Any:
    """Build the role-scoped loan query shared by list and pagination."""
    lender_id = actor.lender_id
    if actor.is_platform_admin or lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para listar préstamos.",
        )

    statement = (
        select(Loan, Borrower.full_name)
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .where(Loan.lender_id == lender_id, Borrower.lender_id == lender_id)
    )

    if actor.is_lender_owner or actor.is_lender_viewer:
        pass
    elif RoleCode.COLLECTOR in actor.roles:
        statement = (
            statement.join(
                CollectorAssignment,
                CollectorAssignment.loan_id == Loan.id,
            )
            .where(
                CollectorAssignment.collector_user_id == actor.user_id,
                CollectorAssignment.lender_id == lender_id,
                CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
            )
            .distinct()
        )
    elif RoleCode.BORROWER in actor.roles:
        statement = statement.join(
            BorrowerPortalAccount,
            BorrowerPortalAccount.borrower_id == Loan.borrower_id,
        ).where(
            BorrowerPortalAccount.user_account_id == actor.user_id,
            BorrowerPortalAccount.lender_id == lender_id,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para listar préstamos.",
        )

    if borrower_id is not None:
        statement = statement.where(Loan.borrower_id == borrower_id)
    if loan_status is not None:
        statement = statement.where(Loan.status == loan_status)
    if search:
        statement = apply_text_search(statement, (Borrower.full_name,), search)
    return statement


def list_loans(
    db: Session,
    actor: CurrentUser,
    *,
    borrower_id: UUID | None = None,
    loan_status: LoanStatus | None = None,
) -> list[LoanSummary]:
    """List loans visible to an owner, assigned collector or borrower."""
    statement = _visible_loans_statement(
        actor,
        borrower_id=borrower_id,
        loan_status=loan_status,
    )
    rows = db.execute(
        statement.order_by(Loan.created_at.desc(), Loan.id.desc())
    ).all()
    return [_loan_summary(loan, borrower_name) for loan, borrower_name in rows]


def list_loans_page(
    db: Session,
    actor: CurrentUser,
    *,
    borrower_id: UUID | None = None,
    loan_status: LoanStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> LoanPage:
    """List loans with database pagination and the same role scope."""
    statement = _visible_loans_statement(
        actor,
        borrower_id=borrower_id,
        loan_status=loan_status,
        search=search,
    )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(Loan.created_at.desc(), Loan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return LoanPage(
        items=[_loan_summary(loan, borrower_name) for loan, borrower_name in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_loan_for_read(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
) -> Loan:
    """Resolve a loan for owners, assigned collectors or the borrower."""
    lender_id = actor.lender_id
    if actor.is_platform_admin or lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar préstamos.",
        )

    loan = _get_tenant_loan(db, loan_id, lender_id)
    if actor.is_lender_owner or actor.is_lender_viewer:
        return loan
    if RoleCode.COLLECTOR in actor.roles:
        ensure_collector_loan_access(
            db,
            actor,
            loan_id=loan.id,
            loan_lender_id=loan.lender_id,
        )
        return loan
    if RoleCode.BORROWER in actor.roles:
        ensure_borrower_loan_access(
            db,
            actor,
            borrower_id=loan.borrower_id,
            borrower_lender_id=loan.lender_id,
        )
        return loan
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No autorizado para consultar este préstamo.",
    )


def _schedule_summary(
    db: Session,
    version: LoanScheduleVersion,
) -> ScheduleVersionSummary:
    installments = _effective_schedule_installments(db, version.loan_id)
    return ScheduleVersionSummary(
        id=version.id,
        version_number=version.version_number,
        status=version.status,
        frequency_type=version.frequency_type,
        frequency_config=version.frequency_config,
        reason=version.reason,
        created_at=version.created_at,
        installments=[
            InstallmentSummary.model_validate(installment) for installment in installments
        ],
    )


def _effective_schedule_installments(db: Session, loan_id: UUID) -> list[Installment]:
    """Return the newest version of each installment number for a loan."""
    rows = db.execute(
        select(Installment, LoanScheduleVersion.version_number)
        .join(
            LoanScheduleVersion,
            LoanScheduleVersion.id == Installment.schedule_version_id,
        )
        .where(Installment.loan_id == loan_id)
        .order_by(
            Installment.installment_number,
            LoanScheduleVersion.version_number.desc(),
        )
    ).all()
    latest_by_number: dict[int, Installment] = {}
    for installment, _version_number in rows:
        latest_by_number.setdefault(installment.installment_number, installment)
    return list(latest_by_number.values())


def loan_detail(db: Session, loan: Loan) -> LoanDetail:
    """Build the loan detail response with original terms and current schedule."""
    borrower = db.get(Borrower, loan.borrower_id)
    borrower_name = borrower.full_name if borrower is not None else ""
    snapshot = db.scalar(select(LoanOriginalTerms).where(LoanOriginalTerms.loan_id == loan.id))
    version = (
        db.get(LoanScheduleVersion, loan.current_schedule_version_id)
        if loan.current_schedule_version_id is not None
        else None
    )

    summary = _loan_summary(loan, borrower_name)
    return LoanDetail(
        **summary.model_dump(),
        original_terms=snapshot.snapshot_json if snapshot is not None else {},
        schedule=_schedule_summary(db, version) if version is not None else None,
    )


def current_schedule(db: Session, loan: Loan) -> ScheduleVersionSummary:
    """Return the current schedule version or reject an inconsistent loan."""
    if loan.current_schedule_version_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El préstamo no tiene un cronograma vigente.",
        )
    version = db.get(LoanScheduleVersion, loan.current_schedule_version_id)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El cronograma vigente no existe.",
        )
    return _schedule_summary(db, version)


def _terms_snapshot(
    terms: FlatTerms,
    *,
    schedule_version_id: UUID,
    frequency_type: FrequencyType,
    frequency_config: dict[str, int],
    start_date: date,
    disbursement_date: date | None,
    formalized_at: datetime,
) -> dict[str, Any]:
    return {
        "engine": "FLAT_TOTAL_TERM",
        "engine_version": "1.0",
        "principal_amount": str(terms.principal),
        "total_rate_percent": str(terms.rate_percent),
        "interest_total": str(terms.interest_total),
        "total_payable": str(terms.total_payable),
        "term_count": terms.term_count,
        "frequency_type": frequency_type.value,
        "frequency_config": dict(frequency_config),
        "start_date": start_date.isoformat(),
        "disbursement_date": (
            disbursement_date.isoformat() if disbursement_date is not None else None
        ),
        "formalized_at": formalized_at.isoformat(),
        "schedule_version_id": str(schedule_version_id),
    }


def _add_installments(
    db: Session,
    *,
    loan: Loan,
    version: LoanScheduleVersion,
    terms: FlatTerms,
    frequency_type: FrequencyType,
    frequency_config: dict[str, int],
    start_date: date | None = None,
    installment_number_offset: int = 0,
) -> None:
    calendar_rules = load_calendar(db, loan.lender_id)
    try:
        schedule = build_schedule(
            terms,
            frequency_type,
            frequency_config,
            start_date or loan.start_date,
            calendar_rules,
        )
    except FinancialEngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    for item in schedule:
        db.add(
            Installment(
                loan_id=loan.id,
                schedule_version_id=version.id,
                lender_id=loan.lender_id,
                installment_number=item.installment_number + installment_number_offset,
                scheduled_due_date=item.scheduled_due_date,
                adjusted_due_date=item.adjusted_due_date,
                adjustment_reason=item.adjustment_reason,
                principal_scheduled=item.principal,
                interest_scheduled=item.interest,
                total_scheduled=item.total,
                principal_paid=Decimal("0.00"),
                interest_paid=Decimal("0.00"),
                principal_condoned=Decimal("0.00"),
                interest_condoned=Decimal("0.00"),
                principal_balance=item.principal,
                interest_balance=item.interest,
                total_balance=item.total,
                status=InstallmentStatus.PENDIENTE,
            )
        )


def _remaining_flat_terms(
    installments: list[Installment],
    rate_percent: Decimal,
) -> FlatTerms | None:
    """Build schedule terms from exact remaining contractual components."""
    if not installments:
        return None
    principal = sum((item.principal_balance for item in installments), Decimal("0.00"))
    interest = sum((item.interest_balance for item in installments), Decimal("0.00"))
    total = principal + interest
    count = len(installments)
    if total <= 0:
        return None
    if total < Decimal(count) * Decimal("0.01"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El saldo pendiente no permite mantener las cuotas restantes.",
        )

    total_cents = int(total * 100)
    base_cents = (total_cents * 2 + count) // (2 * count)
    if base_cents * (count - 1) > total_cents:
        base_cents = total_cents // count
    final_cents = total_cents - base_cents * (count - 1)
    return FlatTerms(
        principal=principal,
        rate_percent=rate_percent,
        interest_total=interest,
        total_payable=total,
        term_count=count,
        installment_total=Decimal(base_cents) / 100,
        final_installment_total=Decimal(final_cents) / 100,
    )


def create_loan(
    db: Session,
    actor: CurrentUser,
    payload: LoanCreate,
) -> Loan:
    """Formalize a loan, snapshot its terms and create schedule version 1."""
    lender_id = _require_owner(actor)
    borrower = _get_tenant_borrower(db, payload.borrower_id, lender_id)
    if borrower.status != BorrowerStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede formalizar un préstamo para un prestatario inactivo.",
        )

    try:
        frequency_config = normalize_frequency_config(
            payload.frequency_type,
            payload.frequency_config,
        )
        terms = calculate_flat_total_terms(
            payload.principal_amount,
            payload.total_rate_percent,
            payload.term_count,
        )
    except FinancialEngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    formalized_at = datetime.now(UTC)
    loan = Loan(
        lender_id=lender_id,
        borrower_id=borrower.id,
        created_by_user_id=actor.user_id,
        principal_amount=terms.principal,
        total_rate_percent=terms.rate_percent,
        interest_total=terms.interest_total,
        total_payable=terms.total_payable,
        term_count=terms.term_count,
        frequency_type=payload.frequency_type,
        frequency_config=frequency_config,
        start_date=payload.start_date,
        disbursement_date=payload.disbursement_date,
        status=LoanStatus.ACTIVO,
        formalized_at=formalized_at,
    )
    db.add(loan)
    db.flush()

    version = LoanScheduleVersion(
        loan_id=loan.id,
        version_number=1,
        status=ScheduleVersionStatus.VIGENTE,
        frequency_type=payload.frequency_type,
        frequency_config=frequency_config,
        reason=None,
        authorized_by_user_id=actor.user_id,
    )
    db.add(version)
    db.flush()

    _add_installments(
        db,
        loan=loan,
        version=version,
        terms=terms,
        frequency_type=payload.frequency_type,
        frequency_config=frequency_config,
    )
    loan.current_schedule_version_id = version.id
    db.flush()

    snapshot = _terms_snapshot(
        terms,
        schedule_version_id=version.id,
        frequency_type=payload.frequency_type,
        frequency_config=frequency_config,
        start_date=payload.start_date,
        disbursement_date=payload.disbursement_date,
        formalized_at=formalized_at,
    )
    db.add(
        LoanOriginalTerms(
            loan_id=loan.id,
            snapshot_json=snapshot,
            version=1,
        )
    )

    record_event(
        db,
        action="LOAN_FORMALIZED",
        entity_type="loan",
        actor=actor,
        lender_id=lender_id,
        entity_id=loan.id,
        after=snapshot,
    )
    record_event(
        db,
        action="LOAN_SCHEDULE_VERSION_CREATED",
        entity_type="loan_schedule_version",
        actor=actor,
        lender_id=lender_id,
        entity_id=version.id,
        after={
            "loan_id": str(loan.id),
            "version_number": version.version_number,
            "status": version.status.value,
        },
    )

    db.commit()
    db.refresh(loan)
    return loan


def change_frequency(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
    payload: LoanFrequencyChange,
) -> Loan:
    """Create a new schedule version while preserving the previous one."""
    lender_id = _require_owner(actor)
    loan = _get_tenant_loan(db, loan_id, lender_id, for_update=True)
    if loan.status not in {LoanStatus.ACTIVO, LoanStatus.ATRASADO}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se puede reprogramar un préstamo activo.",
        )
    if loan.current_schedule_version_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El préstamo no tiene un cronograma vigente.",
        )

    current = db.get(LoanScheduleVersion, loan.current_schedule_version_id)
    if current is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El cronograma vigente no existe.",
        )

    current_installments = _effective_schedule_installments(db, loan.id)
    movement_installment_ids = set(
        db.scalars(
            select(PaymentAllocation.installment_id)
            .join(Installment, Installment.id == PaymentAllocation.installment_id)
            .where(Installment.loan_id == loan.id)
        ).all()
    )
    movement_installment_ids.update(
        db.scalars(
            select(Condonation.installment_id).where(
                Condonation.loan_id == loan.id,
                Condonation.status == CondonationStatus.APLICADA,
            )
        ).all()
    )
    movement_installment_ids.update(
        installment_id
        for installment_id in db.scalars(
            select(BorrowerCreditTransaction.installment_id)
            .join(Installment, Installment.id == BorrowerCreditTransaction.installment_id)
            .where(
                Installment.loan_id == loan.id,
                BorrowerCreditTransaction.type.in_(
                    [
                        CreditTransactionType.APPLY_TO_INSTALLMENT,
                        CreditTransactionType.RESTORE_FROM_REVERSAL,
                    ]
                ),
            )
        ).all()
        if installment_id is not None
    )
    retained_numbers = [
        item.installment_number
        for item in current_installments
        if (
            item.id in movement_installment_ids
            or item.principal_paid > 0
            or item.interest_paid > 0
            or item.principal_condoned > 0
            or item.interest_condoned > 0
        )
    ]
    max_retained_number = max(retained_numbers, default=0)
    retained_installments = [
        item for item in current_installments if item.installment_number <= max_retained_number
    ]
    future_installments = [
        item for item in current_installments if item.installment_number > max_retained_number
    ]

    try:
        frequency_config = normalize_frequency_config(
            payload.frequency_type,
            payload.frequency_config,
        )
    except FinancialEngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    if loan.frequency_type == payload.frequency_type and loan.frequency_config == frequency_config:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La nueva frecuencia es igual a la frecuencia vigente.",
        )

    terms = _remaining_flat_terms(future_installments, loan.total_rate_percent)

    next_version_number = (
        db.scalar(
            select(func.max(LoanScheduleVersion.version_number)).where(
                LoanScheduleVersion.loan_id == loan.id
            )
        )
        or 0
    ) + 1

    current.status = ScheduleVersionStatus.HISTORICO
    new_version = LoanScheduleVersion(
        loan_id=loan.id,
        version_number=next_version_number,
        status=ScheduleVersionStatus.VIGENTE,
        frequency_type=payload.frequency_type,
        frequency_config=frequency_config,
        reason=payload.reason,
        authorized_by_user_id=actor.user_id,
    )
    db.add(new_version)
    db.flush()

    before = {
        "frequency_type": loan.frequency_type.value,
        "frequency_config": dict(loan.frequency_config),
        "schedule_version_id": str(current.id),
    }

    if terms is not None:
        anchor_date = (
            retained_installments[-1].adjusted_due_date
            or retained_installments[-1].scheduled_due_date
            if retained_installments
            else loan.start_date
        )
        _add_installments(
            db,
            loan=loan,
            version=new_version,
            terms=terms,
            frequency_type=payload.frequency_type,
            frequency_config=frequency_config,
            start_date=anchor_date,
            installment_number_offset=max_retained_number,
        )

    loan.frequency_type = payload.frequency_type
    loan.frequency_config = frequency_config
    loan.current_schedule_version_id = new_version.id
    db.flush()

    record_event(
        db,
        action="LOAN_FREQUENCY_CHANGED",
        entity_type="loan",
        actor=actor,
        lender_id=lender_id,
        entity_id=loan.id,
        before=before,
        after={
            "frequency_type": payload.frequency_type.value,
            "frequency_config": frequency_config,
            "schedule_version_id": str(new_version.id),
            "version_number": new_version.version_number,
            "preserved_through_installment": max_retained_number,
            "recalculated_installment_count": terms.term_count if terms else 0,
        },
        reason=payload.reason,
    )
    record_event(
        db,
        action="LOAN_SCHEDULE_VERSION_CREATED",
        entity_type="loan_schedule_version",
        actor=actor,
        lender_id=lender_id,
        entity_id=new_version.id,
        after={
            "loan_id": str(loan.id),
            "version_number": new_version.version_number,
            "status": new_version.status.value,
        },
        reason=payload.reason,
    )

    db.commit()
    db.refresh(loan)
    return loan
