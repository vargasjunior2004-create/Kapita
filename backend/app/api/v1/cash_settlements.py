"""Cash settlement endpoints."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import DbSession, LenderOwner, LenderStaff
from app.schemas.cash_settlements import (
    CashDeliveryCreate,
    CashObservation,
    CashPreview,
    CashResubmission,
    CashReviewCreate,
    CashSettlementCreate,
    CashSettlementDetail,
    CashSettlementPage,
)
from app.services import cash_settlements as service

router = APIRouter(prefix="/cash-settlements", tags=["cash-settlements"])


@router.get("/preview", response_model=CashPreview)
def get_preview(
    current_user: LenderStaff,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CashPreview:
    return service.preview(db, current_user, page=page, page_size=page_size)


@router.get("/collectors/{collector_id}/preview", response_model=CashPreview)
def get_collector_preview(
    collector_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CashPreview:
    return service.collector_preview(db, current_user, collector_id, page=page, page_size=page_size)


@router.post("/payments/{payment_id}/review", status_code=status.HTTP_204_NO_CONTENT)
def review_payment(
    payment_id: UUID, payload: CashReviewCreate, current_user: LenderOwner, db: DbSession
) -> Response:
    service.review_payment(db, current_user, payment_id, payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=CashSettlementPage)
def get_settlements(
    current_user: LenderStaff,
    db: DbSession,
    collector_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CashSettlementPage:
    items, total = service.list_settlements(
        db, current_user, collector_id=collector_id, start_date=start_date, end_date=end_date,
        page=page, page_size=page_size
    )
    return CashSettlementPage(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=CashSettlementDetail, status_code=status.HTTP_201_CREATED)
def post_settlement(
    payload: CashSettlementCreate, current_user: LenderStaff, db: DbSession
) -> CashSettlementDetail:
    return service.create_settlement(db, current_user, payload)


@router.get("/{settlement_id}", response_model=CashSettlementDetail)
def get_settlement(
    settlement_id: UUID,
    current_user: LenderStaff,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CashSettlementDetail:
    return service.settlement_detail(
        db, current_user, settlement_id, page=page, page_size=page_size
    )


@router.post("/{settlement_id}/deliveries", response_model=CashSettlementDetail)
def post_delivery(
    settlement_id: UUID,
    payload: CashDeliveryCreate,
    current_user: LenderStaff,
    db: DbSession,
) -> CashSettlementDetail:
    return service.add_delivery(db, current_user, settlement_id, payload)


@router.post("/{settlement_id}/observe", response_model=CashSettlementDetail)
def post_observation(
    settlement_id: UUID, payload: CashObservation, current_user: LenderOwner, db: DbSession
) -> CashSettlementDetail:
    return service.observe_settlement(db, current_user, settlement_id, payload)


@router.post("/{settlement_id}/resubmit", response_model=CashSettlementDetail)
def post_resubmit(
    settlement_id: UUID, payload: CashResubmission, current_user: LenderStaff, db: DbSession
) -> CashSettlementDetail:
    return service.resubmit_settlement(db, current_user, settlement_id, payload)


@router.post("/{settlement_id}/confirm", response_model=CashSettlementDetail)
def post_confirm(
    settlement_id: UUID, current_user: LenderOwner, db: DbSession
) -> CashSettlementDetail:
    return service.confirm_settlement(db, current_user, settlement_id)
