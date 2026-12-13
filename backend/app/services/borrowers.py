"""Borrower management and portal account provisioning."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.core.identity import CurrentUser
from app.core.security import hash_password
from app.db.models.borrower import Borrower, BorrowerPortalAccount
from app.db.models.collection import CollectorAssignment
from app.db.models.enums import (
    BorrowerStatus,
    CollectorAssignmentStatus,
    RoleCode,
    UserStatus,
)
from app.db.models.loan import Loan
from app.db.models.user import AuthSession, UserAccount, UserRole
from app.schemas.borrowers import (
    BorrowerCreate,
    BorrowerPortalAccountCreate,
    BorrowerPortalSummary,
    BorrowerSearchPage,
    BorrowerSummary,
    BorrowerUpdate,
)
from app.services.accounts import get_role, normalize_email
from app.services.audit import record_event
from app.services.authorization import (
    ensure_borrower_self_access,
    ensure_collector_borrower_access,
)
from app.services.search import apply_text_search


def _require_owner(actor: CurrentUser) -> UUID:
    """Return the owner's tenant or reject the operation."""
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede gestionar prestatarios.",
        )
    return actor.lender_id


def _get_tenant_borrower(db: Session, borrower_id: UUID, lender_id: UUID) -> Borrower:
    """Load a borrower inside the tenant, hiding cross-tenant records."""
    borrower = db.get(Borrower, borrower_id)
    if borrower is None or borrower.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prestatario no encontrado.",
        )
    return borrower


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _clean_document(value: object) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip().upper()
    return cleaned or None


def _ensure_document_available(
    db: Session,
    lender_id: UUID,
    document_number: str,
    *,
    exclude_id: UUID | None = None,
) -> None:
    """Enforce case-insensitive document uniqueness inside a tenant."""
    statement = select(Borrower.id).where(
        Borrower.lender_id == lender_id,
        func.upper(Borrower.document_number) == document_number,
    )
    if exclude_id is not None:
        statement = statement.where(Borrower.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un prestatario con ese documento en la organización.",
        )


def _portal_summaries(
    db: Session,
    borrower_ids: list[UUID],
) -> dict[UUID, BorrowerPortalSummary]:
    """Load portal account summaries in one query."""
    if not borrower_ids:
        return {}

    rows = db.execute(
        select(
            BorrowerPortalAccount.borrower_id,
            UserAccount.id,
            UserAccount.email,
            UserAccount.status,
            BorrowerPortalAccount.created_at,
        )
        .join(UserAccount, UserAccount.id == BorrowerPortalAccount.user_account_id)
        .where(BorrowerPortalAccount.borrower_id.in_(borrower_ids))
    ).all()

    return {
        borrower_id: BorrowerPortalSummary(
            user_account_id=user_account_id,
            email=email,
            status=user_status,
            created_at=created_at,
        )
        for borrower_id, user_account_id, email, user_status, created_at in rows
    }


def _summary_from_parts(
    borrower: Borrower,
    portal_account: BorrowerPortalSummary | None,
) -> BorrowerSummary:
    summary = BorrowerSummary.model_validate(borrower)
    if portal_account is None:
        return summary
    return summary.model_copy(update={"portal_account": portal_account})


def borrower_summary(
    db: Session,
    borrower: Borrower,
    *,
    include_portal: bool,
) -> BorrowerSummary:
    """Serialize a borrower, optionally exposing its portal login."""
    portal = None
    if include_portal:
        portal = _portal_summaries(db, [borrower.id]).get(borrower.id)
    return _summary_from_parts(borrower, portal)


def _visible_borrowers(actor: CurrentUser) -> Select[Borrower]:
    """Scope borrower queries to the tenant and current collector assignments."""
    lender_id = actor.lender_id
    if actor.is_platform_admin or lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para listar prestatarios.",
        )

    if actor.is_lender_owner or actor.is_lender_viewer:
        statement = select(Borrower).where(Borrower.lender_id == lender_id)
    elif RoleCode.COLLECTOR in actor.roles:
        statement = (
            select(Borrower)
            .join(Loan, Loan.borrower_id == Borrower.id)
            .join(CollectorAssignment, CollectorAssignment.loan_id == Loan.id)
            .where(
                Borrower.lender_id == lender_id,
                Loan.lender_id == lender_id,
                CollectorAssignment.lender_id == lender_id,
                CollectorAssignment.collector_user_id == actor.user_id,
                CollectorAssignment.status == CollectorAssignmentStatus.ACTIVE,
            )
            .distinct()
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para listar prestatarios.",
        )

    return statement


def _borrower_summaries(
    db: Session, actor: CurrentUser, borrowers: list[Borrower]
) -> list[BorrowerSummary]:
    portal_by_borrower: dict[UUID, BorrowerPortalSummary] = {}
    if actor.is_lender_owner or actor.is_lender_viewer:
        portal_by_borrower = _portal_summaries(db, [borrower.id for borrower in borrowers])
    return [
        _summary_from_parts(borrower, portal_by_borrower.get(borrower.id))
        for borrower in borrowers
    ]


def list_borrowers(db: Session, actor: CurrentUser) -> list[BorrowerSummary]:
    """List borrowers visible to the owner or an assigned collector."""
    statement = _visible_borrowers(actor)
    borrowers = list(db.scalars(statement.order_by(Borrower.full_name, Borrower.id)).all())
    return _borrower_summaries(db, actor, borrowers)


def search_borrowers(
    db: Session,
    actor: CurrentUser,
    *,
    field: Literal["name", "document", "phone"],
    query: str,
    page: int,
    page_size: int,
) -> BorrowerSearchPage:
    """Search and paginate the same authorized borrowers as the existing listing."""
    statement = _visible_borrowers(actor)
    term = query.strip()
    if term:
        column = {
            "name": Borrower.full_name,
            "document": Borrower.document_number,
            "phone": Borrower.phone,
        }[field]
        statement = apply_text_search(statement, (column,), term)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    assert total is not None
    borrowers = list(
        db.scalars(
            statement.order_by(Borrower.full_name, Borrower.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return BorrowerSearchPage(
        items=_borrower_summaries(db, actor, borrowers),
        total=total,
        page=page,
        page_size=page_size,
    )


def get_borrower_for_read(
    db: Session,
    actor: CurrentUser,
    borrower_id: UUID,
) -> Borrower:
    """Resolve a borrower for owners, assigned collectors or the borrower."""
    lender_id = actor.lender_id
    if actor.is_platform_admin or lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar prestatarios.",
        )

    borrower = _get_tenant_borrower(db, borrower_id, lender_id)
    if actor.is_lender_owner or actor.is_lender_viewer:
        return borrower
    if RoleCode.COLLECTOR in actor.roles:
        ensure_collector_borrower_access(
            db,
            actor,
            borrower_id=borrower.id,
            borrower_lender_id=borrower.lender_id,
        )
        return borrower
    if RoleCode.BORROWER in actor.roles:
        ensure_borrower_self_access(
            db,
            actor,
            borrower_id=borrower.id,
            borrower_lender_id=borrower.lender_id,
        )
        return borrower
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No autorizado para consultar este prestatario.",
    )


def get_borrower_for_portal_user(db: Session, actor: CurrentUser) -> Borrower:
    """Return the borrower linked to the authenticated portal account."""
    lender_id = actor.lender_id
    if RoleCode.BORROWER not in actor.roles or lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para consultar este prestatario.",
        )

    portal = db.scalar(
        select(BorrowerPortalAccount).where(
            BorrowerPortalAccount.user_account_id == actor.user_id,
            BorrowerPortalAccount.lender_id == lender_id,
        )
    )
    if portal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prestatario no encontrado.",
        )

    borrower = db.get(Borrower, portal.borrower_id)
    if borrower is None or borrower.lender_id != lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prestatario no encontrado.",
        )
    if borrower.status != BorrowerStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta del prestatario está inactiva.",
        )
    return borrower


def create_borrower(
    db: Session,
    actor: CurrentUser,
    payload: BorrowerCreate,
) -> Borrower:
    """Create a borrower inside the owner's tenant."""
    lender_id = _require_owner(actor)
    document_number = _clean_document(payload.document_number)
    if document_number is not None:
        _ensure_document_available(db, lender_id, document_number)

    borrower = Borrower(
        lender_id=lender_id,
        full_name=payload.full_name,
        document_number=document_number,
        phone=_clean_text(payload.phone),
        email=normalize_email(str(payload.email)) if payload.email else None,
        address=_clean_text(payload.address),
        status=BorrowerStatus.ACTIVE,
    )
    db.add(borrower)
    db.flush()

    record_event(
        db,
        action="BORROWER_CREATED",
        entity_type="borrower",
        actor=actor,
        lender_id=lender_id,
        entity_id=borrower.id,
        after={
            "full_name": borrower.full_name,
            "document_number": borrower.document_number,
            "status": borrower.status,
        },
    )
    db.commit()
    db.refresh(borrower)
    return borrower


def _deactivate_portal_account(db: Session, borrower: Borrower) -> bool:
    """Deactivate the linked portal login and invalidate its tokens."""
    portal = db.scalar(
        select(BorrowerPortalAccount).where(
            BorrowerPortalAccount.borrower_id == borrower.id,
        )
    )
    if portal is None:
        return False

    account = db.get(UserAccount, portal.user_account_id)
    if account is None or account.status != UserStatus.ACTIVE:
        return False

    account.status = UserStatus.INACTIVE
    account.token_version += 1
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == account.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    return True


def update_borrower(
    db: Session,
    actor: CurrentUser,
    borrower_id: UUID,
    payload: BorrowerUpdate,
) -> Borrower:
    """Update a borrower profile or status. Records an audit event on change."""
    lender_id = _require_owner(actor)
    borrower = _get_tenant_borrower(db, borrower_id, lender_id)

    changes = payload.model_dump(exclude_unset=True, exclude={"status"})
    new_status = payload.status if "status" in payload.model_fields_set else None
    status_changed = new_status is not None and new_status != borrower.status

    normalized: dict[str, Any] = {}
    if "full_name" in changes:
        normalized["full_name"] = str(changes["full_name"]).strip()
    if "document_number" in changes:
        document_number = _clean_document(changes["document_number"])
        if document_number is not None:
            _ensure_document_available(
                db,
                lender_id,
                document_number,
                exclude_id=borrower.id,
            )
        normalized["document_number"] = document_number
    if "phone" in changes:
        normalized["phone"] = _clean_text(changes["phone"])
    if "email" in changes:
        raw_email = changes["email"]
        normalized["email"] = normalize_email(str(raw_email)) if raw_email else None
    if "address" in changes:
        normalized["address"] = _clean_text(changes["address"])

    if not normalized and not status_changed:
        return borrower

    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for field, value in normalized.items():
        current = getattr(borrower, field)
        if current != value:
            before[field] = current
            after[field] = value
            setattr(borrower, field, value)

    if status_changed and new_status is not None:
        before["status"] = borrower.status
        after["status"] = new_status
        borrower.status = new_status
        if new_status == BorrowerStatus.INACTIVE:
            after["portal_account_deactivated"] = _deactivate_portal_account(db, borrower)

    if not before:
        return borrower

    action = "BORROWER_STATUS_CHANGED" if status_changed else "BORROWER_UPDATED"
    record_event(
        db,
        action=action,
        entity_type="borrower",
        actor=actor,
        lender_id=lender_id,
        entity_id=borrower.id,
        before=before,
        after=after,
    )
    db.commit()
    db.refresh(borrower)
    return borrower


def provision_portal_account(
    db: Session,
    actor: CurrentUser,
    borrower_id: UUID,
    payload: BorrowerPortalAccountCreate,
) -> tuple[BorrowerPortalAccount, UserAccount]:
    """Create a borrower login and link it to the borrower record."""
    lender_id = _require_owner(actor)
    borrower = _get_tenant_borrower(db, borrower_id, lender_id)
    if borrower.status != BorrowerStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede crear una cuenta portal para un prestatario inactivo.",
        )

    existing = db.scalar(
        select(BorrowerPortalAccount.id).where(
            BorrowerPortalAccount.borrower_id == borrower.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El prestatario ya tiene una cuenta portal.",
        )

    email = normalize_email(str(payload.email))
    duplicate = db.scalar(
        select(UserAccount.id).where(
            UserAccount.lender_id == lender_id,
            func.lower(UserAccount.email) == email,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese correo en la organización.",
        )

    account = UserAccount(
        lender_id=lender_id,
        email=email,
        full_name=borrower.full_name,
        password_hash=hash_password(payload.password),
        status=UserStatus.ACTIVE,
    )
    db.add(account)
    db.flush()

    borrower_role = get_role(db, RoleCode.BORROWER)
    db.add(UserRole(user_id=account.id, role_id=borrower_role.id, lender_id=lender_id))

    portal = BorrowerPortalAccount(
        lender_id=lender_id,
        borrower_id=borrower.id,
        user_account_id=account.id,
    )
    db.add(portal)
    db.flush()

    record_event(
        db,
        action="BORROWER_PORTAL_ACCOUNT_CREATED",
        entity_type="borrower_portal_account",
        actor=actor,
        lender_id=lender_id,
        entity_id=portal.id,
        after={
            "borrower_id": str(borrower.id),
            "user_account_id": str(account.id),
            "email": account.email,
        },
    )
    db.commit()
    db.refresh(portal)
    db.refresh(account)
    return portal, account
