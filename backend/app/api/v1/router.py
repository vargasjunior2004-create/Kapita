"""Versioned API router."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    borrowers,
    calendar_exceptions,
    cash_settlements,
    collections,
    collectors,
    lenders,
    loans,
    payments,
    platform,
    reports,
    users,
)

router = APIRouter()


@router.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Lightweight liveness endpoint for infrastructure checks."""
    return {"status": "ok"}


router.include_router(auth.router)
router.include_router(lenders.router)
router.include_router(users.router)
router.include_router(borrowers.router)
router.include_router(loans.router)
router.include_router(payments.router)
router.include_router(platform.router)
router.include_router(collections.router)
router.include_router(calendar_exceptions.router)
router.include_router(cash_settlements.router)
router.include_router(collectors.router)
router.include_router(reports.router)
