"""Reusable ownership, assignment and tenant authorization checks."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import BorrowerPortalAccount
from app.db.models.collection import CollectorAssignment
from app.db.models.enums import CollectorAssignmentStatus, RoleCode
from app.db.models.loan import Loan


def ensure_lender_scope(identity: CurrentUser, resource_lender_id: UUID) -> None:
    """Reject cross-tenant access without revealing resource existence."""
    if identity.lender_id is None or identity.lender_id != resource_lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso no encontrado.",
        )


def ensure_collector_loan_access(
    db: Session,
    identity: CurrentUser,
    *,
    loan_id: UUID,
    loan_lender_id: UUID,
) -> None:
    """Owners and viewers see their portfolio; collectors see assigned loans."""
    ensure_lender_scope(identity, loan_lender_id)
    if identity.is_lender_owner or identity.is_lender_viewer:
        return
    if RoleCode.COLLECTOR not in identity.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar este préstamo.",
        )

    assignment = db.scalar(
        select(CollectorAssignment.id).where(
            CollectorAssignment.loan_id == loan_id,
            CollectorAssignment.collector_user_id == identity.user_id,
            CollectorAssignment.lender_id == loan_lender_id,
            CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
        )
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso no encontrado.",
        )


def ensure_collector_borrower_access(
    db: Session,
    identity: CurrentUser,
    *,
    borrower_id: UUID,
    borrower_lender_id: UUID,
) -> None:
    """Collectors see only borrowers tied to one of their active loan assignments."""
    ensure_lender_scope(identity, borrower_lender_id)
    if identity.is_lender_owner or identity.is_lender_viewer:
        return
    if RoleCode.COLLECTOR not in identity.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar este prestatario.",
        )

    assignment = db.scalar(
        select(CollectorAssignment.id)
        .join(Loan, Loan.id == CollectorAssignment.loan_id)
        .where(
            CollectorAssignment.collector_user_id == identity.user_id,
            CollectorAssignment.lender_id == borrower_lender_id,
            CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
            Loan.borrower_id == borrower_id,
            Loan.lender_id == borrower_lender_id,
        )
        .limit(1)
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso no encontrado.",
        )


def ensure_borrower_self_access(
    db: Session,
    identity: CurrentUser,
    *,
    borrower_id: UUID,
    borrower_lender_id: UUID,
) -> None:
    """Borrowers can access only borrower records linked to their portal account."""
    ensure_lender_scope(identity, borrower_lender_id)
    if RoleCode.BORROWER not in identity.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar este prestatario.",
        )

    portal_account = db.scalar(
        select(BorrowerPortalAccount.id).where(
            BorrowerPortalAccount.borrower_id == borrower_id,
            BorrowerPortalAccount.user_account_id == identity.user_id,
            BorrowerPortalAccount.lender_id == borrower_lender_id,
        )
    )
    if portal_account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso no encontrado.",
        )


def ensure_borrower_loan_access(
    db: Session,
    identity: CurrentUser,
    *,
    borrower_id: UUID,
    borrower_lender_id: UUID,
) -> None:
    """Borrowers can access only loans belonging to their linked borrower record."""
    ensure_borrower_self_access(
        db,
        identity,
        borrower_id=borrower_id,
        borrower_lender_id=borrower_lender_id,
    )
