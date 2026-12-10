"""Collector assignments and due/overdue collection queue."""

from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import Borrower
from app.db.models.collection import CollectorAssignment
from app.db.models.enums import (
    CollectorAssignmentStatus,
    LoanStatus,
    RoleCode,
    UserStatus,
)
from app.db.models.loan import Installment, Loan, LoanScheduleVersion
from app.db.models.user import Role, UserAccount, UserRole
from app.schemas.collections import (
    CollectionQueueBucket,
    CollectionQueueItem,
    CollectionQueueResponse,
    CollectorAssignmentSummary,
)
from app.services.audit import record_event
from app.services.authorization import ensure_collector_loan_access

_BOLIVIA_TIMEZONE = ZoneInfo("America/La_Paz")


def _owner_lender_id(actor: CurrentUser) -> UUID:
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede gestionar asignaciones.",
        )
    return actor.lender_id


def _tenant_loan(db: Session, loan_id: UUID, lender_id: UUID, *, lock: bool = False) -> Loan:
    statement = select(Loan).where(Loan.id == loan_id, Loan.lender_id == lender_id)
    if lock:
        statement = statement.with_for_update()
    loan = db.scalar(statement)
    if loan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Préstamo no encontrado.",
        )
    return loan


def _assignment_summary(
    assignment: CollectorAssignment,
    collector: UserAccount,
) -> CollectorAssignmentSummary:
    return CollectorAssignmentSummary(
        id=assignment.id,
        loan_id=assignment.loan_id,
        lender_id=assignment.lender_id,
        collector_user_id=assignment.collector_user_id,
        collector_name=collector.full_name,
        collector_email=collector.email,
        assigned_by_user_id=assignment.assigned_by_user_id,
        status=assignment.status,
        assigned_at=assignment.assigned_at,
        unassigned_at=assignment.unassigned_at,
    )


def list_assignments(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
) -> list[CollectorAssignmentSummary]:
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar asignaciones.",
        )
    _tenant_loan(db, loan_id, lender_id)

    statement = (
        select(CollectorAssignment, UserAccount)
        .join(UserAccount, UserAccount.id == CollectorAssignment.collector_user_id)
        .where(
            CollectorAssignment.loan_id == loan_id,
            CollectorAssignment.lender_id == lender_id,
        )
        .order_by(CollectorAssignment.assigned_at.desc(), CollectorAssignment.id)
    )
    if actor.is_lender_owner:
        pass
    elif RoleCode.COLLECTOR in actor.roles:
        ensure_collector_loan_access(
            db,
            actor,
            loan_id=loan_id,
            loan_lender_id=lender_id,
        )
        statement = statement.where(CollectorAssignment.collector_user_id == actor.user_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar asignaciones.",
        )

    return [
        _assignment_summary(assignment, collector)
        for assignment, collector in db.execute(statement).all()
    ]


def assign_collector(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
    collector_user_id: UUID,
    *,
    commit: bool = True,
) -> CollectorAssignmentSummary:
    lender_id = _owner_lender_id(actor)
    loan = _tenant_loan(db, loan_id, lender_id, lock=True)

    collector = db.scalar(
        select(UserAccount)
        .join(UserRole, UserRole.user_id == UserAccount.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserAccount.id == collector_user_id,
            UserAccount.lender_id == lender_id,
            UserAccount.status == UserStatus.ACTIVE,
            UserRole.lender_id == lender_id,
            Role.code == RoleCode.COLLECTOR,
        )
    )
    if collector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cobrador activo no encontrado en esta organización.",
        )

    assignment = db.scalar(
        select(CollectorAssignment)
        .where(
            CollectorAssignment.loan_id == loan.id,
            CollectorAssignment.collector_user_id == collector.id,
            CollectorAssignment.lender_id == lender_id,
            CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
        )
        .with_for_update()
    )
    if assignment is not None:
        return _assignment_summary(assignment, collector)

    assignment = CollectorAssignment(
        lender_id=lender_id,
        loan_id=loan.id,
        collector_user_id=collector.id,
        assigned_by_user_id=actor.user_id,
        status=CollectorAssignmentStatus.ACTIVE,
    )
    db.add(assignment)
    db.flush()
    record_event(
        db,
        action="COLLECTOR_ASSIGNED_TO_LOAN",
        entity_type="collector_assignment",
        actor=actor,
        lender_id=lender_id,
        entity_id=assignment.id,
        after={
            "loan_id": str(loan.id),
            "collector_user_id": str(collector.id),
            "status": assignment.status.value,
        },
    )
    if commit:
        db.commit()
        db.refresh(assignment)
    return _assignment_summary(assignment, collector)


def unassign_collector(
    db: Session,
    actor: CurrentUser,
    loan_id: UUID,
    assignment_id: UUID,
    *,
    commit: bool = True,
) -> CollectorAssignmentSummary:
    lender_id = _owner_lender_id(actor)
    _tenant_loan(db, loan_id, lender_id, lock=True)
    row = db.execute(
        select(CollectorAssignment, UserAccount)
        .join(UserAccount, UserAccount.id == CollectorAssignment.collector_user_id)
        .where(
            CollectorAssignment.id == assignment_id,
            CollectorAssignment.loan_id == loan_id,
            CollectorAssignment.lender_id == lender_id,
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asignación no encontrada.",
        )
    assignment, collector = row
    if assignment.status == CollectorAssignmentStatus.ACTIVE:
        assignment.status = CollectorAssignmentStatus.INACTIVE
        assignment.unassigned_at = datetime.now(UTC)
        record_event(
            db,
            action="COLLECTOR_UNASSIGNED_FROM_LOAN",
            entity_type="collector_assignment",
            actor=actor,
            lender_id=lender_id,
            entity_id=assignment.id,
            before={"status": CollectorAssignmentStatus.ACTIVE.value},
            after={
                "status": assignment.status.value,
                "loan_id": str(loan_id),
                "collector_user_id": str(collector.id),
                "unassigned_at": assignment.unassigned_at.isoformat(),
            },
        )
        if commit:
            db.commit()
            db.refresh(assignment)
        else:
            db.flush()
    return _assignment_summary(assignment, collector)


def reassign_collector(
    db: Session, actor: CurrentUser, loan_id: UUID, assignment_id: UUID, collector_user_id: UUID
) -> CollectorAssignmentSummary:
    lender_id = _owner_lender_id(actor)
    _tenant_loan(db, loan_id, lender_id, lock=True)
    previous = db.scalar(
        select(CollectorAssignment)
        .where(
            CollectorAssignment.id == assignment_id,
            CollectorAssignment.loan_id == loan_id,
            CollectorAssignment.lender_id == lender_id,
        )
        .with_for_update()
    )
    if previous is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Asignación no encontrada.")
    if previous.status != CollectorAssignmentStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "La asignación ya está inactiva.")
    if previous.collector_user_id == collector_user_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Seleccione otro cobrador.")
    result = assign_collector(db, actor, loan_id, collector_user_id, commit=False)
    unassign_collector(db, actor, loan_id, assignment_id, commit=False)
    record_event(
        db,
        action="COLLECTOR_REASSIGNED",
        entity_type="collector_assignment",
        actor=actor,
        lender_id=lender_id,
        entity_id=result.id,
        before={"assignment_id": str(assignment_id)},
        after={"assignment_id": str(result.id), "loan_id": str(loan_id)},
    )
    db.commit()
    return result


def _as_of_date(value: date | None) -> date:
    return value or datetime.now(_BOLIVIA_TIMEZONE).date()


def collection_queue(
    db: Session,
    actor: CurrentUser,
    *,
    bucket: CollectionQueueBucket = "today",
    as_of: date | None = None,
) -> CollectionQueueResponse:
    lender_id = actor.lender_id
    if lender_id is None or actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar la cola de cobranza.",
        )
    if not actor.is_lender_owner and RoleCode.COLLECTOR not in actor.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar la cola de cobranza.",
        )

    effective_date = _as_of_date(as_of)
    latest = (
        select(
            Installment.id.label("installment_id"),
            func.row_number()
            .over(
                partition_by=(Installment.loan_id, Installment.installment_number),
                order_by=LoanScheduleVersion.version_number.desc(),
            )
            .label("schedule_rank"),
        )
        .join(
            LoanScheduleVersion,
            LoanScheduleVersion.id == Installment.schedule_version_id,
        )
        .where(Installment.lender_id == lender_id)
        .subquery()
    )
    effective_due_date = func.coalesce(
        Installment.adjusted_due_date,
        Installment.scheduled_due_date,
    )
    statement = (
        select(Installment, Loan, Borrower.full_name)
        .join(latest, latest.c.installment_id == Installment.id)
        .join(Loan, Loan.id == Installment.loan_id)
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .where(
            Loan.lender_id == lender_id,
            Loan.status.in_([LoanStatus.ACTIVO, LoanStatus.ATRASADO]),
            latest.c.schedule_rank == 1,
            Installment.total_balance > 0,
            effective_due_date <= effective_date,
        )
    )
    if bucket == "today":
        statement = statement.where(effective_due_date == effective_date)
    elif bucket == "overdue":
        statement = statement.where(effective_due_date < effective_date)

    if not actor.is_lender_owner:
        statement = statement.join(
            CollectorAssignment,
            CollectorAssignment.loan_id == Loan.id,
        ).where(
            CollectorAssignment.lender_id == lender_id,
            CollectorAssignment.collector_user_id == actor.user_id,
            CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
        )

    rows = db.execute(
        statement.order_by(
            effective_due_date,
            Borrower.full_name,
            Installment.installment_number,
        )
    ).all()
    items = [
        CollectionQueueItem(
            loan_id=loan.id,
            borrower_id=loan.borrower_id,
            borrower_name=borrower_name,
            installment_id=installment.id,
            installment_number=installment.installment_number,
            scheduled_due_date=installment.scheduled_due_date,
            adjusted_due_date=installment.adjusted_due_date,
            effective_due_date=(installment.adjusted_due_date or installment.scheduled_due_date),
            bucket=(
                "overdue"
                if (installment.adjusted_due_date or installment.scheduled_due_date)
                < effective_date
                else "today"
            ),
            status=installment.status,
            principal_balance=installment.principal_balance,
            interest_balance=installment.interest_balance,
            total_balance=installment.total_balance,
        )
        for installment, loan, borrower_name in rows
    ]
    return CollectionQueueResponse(
        as_of=effective_date,
        bucket=bucket,
        items=items,
    )
