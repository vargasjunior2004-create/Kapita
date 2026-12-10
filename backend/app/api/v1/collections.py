"""Collector assignment and collection queue endpoints."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import DbSession, LenderOwner, LenderStaff
from app.schemas.collections import (
    CollectionQueueBucket,
    CollectionQueueResponse,
    CollectorAssignmentCreate,
    CollectorAssignmentSummary,
)
from app.services import collections as collection_service

router = APIRouter(tags=["collections"])


@router.get("/collections/queue", response_model=CollectionQueueResponse)
def get_collection_queue(
    current_user: LenderStaff,
    db: DbSession,
    bucket: CollectionQueueBucket = "today",
    as_of: date | None = None,
) -> CollectionQueueResponse:
    """Return due or overdue installments in the caller's permitted portfolio."""
    return collection_service.collection_queue(
        db,
        current_user,
        bucket=bucket,
        as_of=as_of,
    )


@router.get(
    "/loans/{loan_id}/assignments",
    response_model=list[CollectorAssignmentSummary],
)
def get_loan_assignments(
    loan_id: UUID,
    current_user: LenderStaff,
    db: DbSession,
) -> list[CollectorAssignmentSummary]:
    """List assignment history for the owner or the caller's own assignments."""
    return collection_service.list_assignments(db, current_user, loan_id)


@router.post(
    "/loans/{loan_id}/assignments",
    response_model=CollectorAssignmentSummary,
    status_code=status.HTTP_201_CREATED,
)
def post_loan_assignment(
    loan_id: UUID,
    payload: CollectorAssignmentCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> CollectorAssignmentSummary:
    """Assign an additional collector without displacing existing collectors."""
    return collection_service.assign_collector(
        db,
        current_user,
        loan_id,
        payload.collector_user_id,
    )


@router.delete(
    "/loans/{loan_id}/assignments/{assignment_id}",
    response_model=CollectorAssignmentSummary,
)
def delete_loan_assignment(
    loan_id: UUID,
    assignment_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
) -> CollectorAssignmentSummary:
    """Deactivate an assignment while retaining its audit history."""
    return collection_service.unassign_collector(
        db,
        current_user,
        loan_id,
        assignment_id,
    )


@router.post(
    "/loans/{loan_id}/assignments/{assignment_id}/reassign",
    response_model=CollectorAssignmentSummary,
)
def post_reassign_loan(
    loan_id: UUID,
    assignment_id: UUID,
    payload: CollectorAssignmentCreate,
    current_user: LenderOwner,
    db: DbSession,
) -> CollectorAssignmentSummary:
    """Replace one assignment atomically without displacing other collectors."""
    return collection_service.reassign_collector(
        db, current_user, loan_id, assignment_id, payload.collector_user_id
    )
