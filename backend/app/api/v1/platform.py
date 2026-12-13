"""Platform-wide administrative summaries."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select

from app.api.deps import DbSession, PlatformAdmin
from app.db.models.audit import AuditEvent
from app.db.models.enums import LenderStatus, RoleCode
from app.db.models.lender import Lender
from app.db.models.user import UserAccount
from app.services.accounts import lender_owner_account_filter
from app.services.search import apply_text_search

router = APIRouter(prefix="/platform", tags=["platform"])


class PlatformSummary(BaseModel):
    organizations: int
    active_organizations: int
    suspended_organizations: int
    lender_accounts: int


class OrganizationSummary(BaseModel):
    id: UUID
    name: str
    slug: str
    status: LenderStatus
    created_at: datetime


class OrganizationPage(BaseModel):
    items: list[OrganizationSummary]
    total: int
    page: int
    page_size: int


class AuditEntry(BaseModel):
    id: UUID
    actor_user_id: UUID | None
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: UUID | None
    lender_id: UUID | None
    reason: str | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    page: int
    page_size: int


@router.get("/summary", response_model=PlatformSummary)
def platform_summary(current_user: PlatformAdmin, db: DbSession) -> PlatformSummary:
    """Count platform records without exposing tenant financial details."""
    counts = db.execute(
        select(
            func.count(Lender.id),
            func.count(Lender.id).filter(Lender.status == LenderStatus.ACTIVE),
            func.count(Lender.id).filter(Lender.status == LenderStatus.SUSPENDED),
        )
    ).one()
    lender_accounts = db.execute(
        select(func.count(UserAccount.id)).where(lender_owner_account_filter())
    ).scalar_one()
    return PlatformSummary(
        organizations=counts[0],
        active_organizations=counts[1],
        suspended_organizations=counts[2],
        lender_accounts=lender_accounts,
    )


@router.get("/organizations", response_model=OrganizationPage)
def platform_organizations(
    current_user: PlatformAdmin,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    query: str = Query(default="", max_length=255),
    status_filter: Annotated[LenderStatus | None, Query(alias="status")] = None,
) -> OrganizationPage:
    """List organization metadata without tenant operational data."""
    statement = apply_text_search(
        select(Lender),
        (Lender.name, Lender.slug),
        query,
    )
    if status_filter is not None:
        statement = statement.where(Lender.status == status_filter)
    total = db.execute(select(func.count()).select_from(statement.subquery())).scalar_one()
    lenders = db.scalars(
        statement.order_by(Lender.name, Lender.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return OrganizationPage(
        items=[
            OrganizationSummary(
                id=lender.id,
                name=lender.name,
                slug=lender.slug,
                status=lender.status,
                created_at=lender.created_at,
            )
            for lender in lenders
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/audit", response_model=AuditPage)
def platform_audit(
    current_user: PlatformAdmin,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> AuditPage:
    """Show platform-administration actions on organizations and owner accounts."""
    owner_ids = select(UserAccount.id).where(lender_owner_account_filter(exclusive=True))
    allowed_events = and_(
        AuditEvent.actor_role == RoleCode.PLATFORM_ADMIN.value,
        or_(
            and_(
                AuditEvent.entity_type == "lender",
                AuditEvent.action.in_(("LENDER_CREATED", "LENDER_STATUS_CHANGED")),
            ),
            and_(
                AuditEvent.entity_type == "user_account",
                AuditEvent.action.in_(("USER_STATUS_CHANGED", "AUTH_PASSWORD_RESET")),
                AuditEvent.entity_id.in_(owner_ids),
            ),
        ),
    )
    events = db.scalars(
        select(AuditEvent)
        .where(allowed_events)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    actor_ids = {event.actor_user_id for event in events if event.actor_user_id is not None}
    actor_names = {
        actor_id: name or email
        for actor_id, name, email in db.execute(
            select(UserAccount.id, UserAccount.full_name, UserAccount.email)
            .where(UserAccount.id.in_(actor_ids))
        )
    }
    return AuditPage(
        items=[
            AuditEntry(
                id=event.id,
                actor_user_id=event.actor_user_id,
                actor_name=actor_names.get(event.actor_user_id) if event.actor_user_id else None,
                action=event.action,
                entity_type=event.entity_type,
                entity_id=event.entity_id,
                lender_id=event.lender_id,
                reason=event.reason,
                created_at=event.created_at,
            )
            for event in events
        ],
        total=db.execute(select(func.count(AuditEvent.id)).where(allowed_events)).scalar_one(),
        page=page,
        page_size=page_size,
    )
