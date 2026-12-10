"""Append-only audit trail helpers."""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.audit import AuditEvent


def record_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    actor: CurrentUser | None = None,
    lender_id: UUID | None = None,
    entity_id: UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> None:
    """Add an audit event to the current transaction."""
    db.add(
        AuditEvent(
            lender_id=lender_id if lender_id is not None else (actor.lender_id if actor else None),
            actor_user_id=actor.user_id if actor else None,
            actor_role=actor.primary_role.value if actor and actor.primary_role else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
            reason=reason,
        )
    )
