"""Financial operation endpoints for payments and loan adjustments."""

from uuid import UUID

from fastapi import APIRouter
from fastapi import status as http_status

from app.api.deps import (
    BorrowerReader,
    DbSession,
    LenderOwner,
    LenderStaff,
    LoanReader,
)
from app.schemas.payments import (
    CondonationCreate,
    CondonationDecision,
    CondonationSummary,
    CreditApplicationCreate,
    CreditApplicationSummary,
    CreditBalanceSummary,
    PaymentCreate,
    PaymentSummary,
    ReversalCreate,
    ReversalDecision,
    ReversalSummary,
)
from app.services import payments as payment_service

router = APIRouter(tags=["payments"])


@router.post(
    "/loans/{loan_id}/payments",
    response_model=PaymentSummary,
    status_code=http_status.HTTP_201_CREATED,
)
def post_payment(
    loan_id: UUID,
    payload: PaymentCreate,
    current_user: LenderStaff,
    db: DbSession,
) -> PaymentSummary:
    """Register a payment for the selected installment."""
    return payment_service.register_payment(db, current_user, loan_id, payload)


@router.get("/loans/{loan_id}/payments", response_model=list[PaymentSummary])
def get_loan_payments(
    loan_id: UUID,
    current_user: LoanReader,
    db: DbSession,
) -> list[PaymentSummary]:
    """List payment history visible to the loan's authorized users."""
    return payment_service.list_loan_payments(db, current_user, loan_id)


@router.get("/payments/{payment_id}", response_model=PaymentSummary)
def get_payment(
    payment_id: UUID,
    current_user: LoanReader,
    db: DbSession,
) -> PaymentSummary:
    """Return one payment with allocations, excess resolution and reversals."""
    return payment_service.get_payment(db, current_user, payment_id)


@router.post(
    "/loans/{loan_id}/condonations",
    response_model=CondonationSummary,
    status_code=http_status.HTTP_201_CREATED,
)
def post_condonation(
    loan_id: UUID,
    payload: CondonationCreate,
    current_user: LenderStaff,
    db: DbSession,
) -> CondonationSummary:
    """Submit a collector request or apply an owner's condonation."""
    return payment_service.create_condonation(db, current_user, loan_id, payload)


@router.get("/loans/{loan_id}/condonations", response_model=list[CondonationSummary])
def get_loan_condonations(
    loan_id: UUID,
    current_user: LoanReader,
    db: DbSession,
) -> list[CondonationSummary]:
    """List condonations visible to the loan's authorized users."""
    return payment_service.list_loan_condonations(db, current_user, loan_id)


@router.post(
    "/condonations/{condonation_id}/decision",
    response_model=CondonationSummary,
)
def post_condonation_decision(
    condonation_id: UUID,
    payload: CondonationDecision,
    current_user: LenderOwner,
    db: DbSession,
) -> CondonationSummary:
    """Approve or reject a condonation request."""
    return payment_service.decide_condonation(
        db,
        current_user,
        condonation_id,
        approved=payload.approved,
        reason=payload.reason,
    )


@router.post(
    "/payments/{payment_id}/reversals",
    response_model=ReversalSummary,
    status_code=http_status.HTTP_201_CREATED,
)
def post_reversal(
    payment_id: UUID,
    payload: ReversalCreate,
    current_user: LenderStaff,
    db: DbSession,
) -> ReversalSummary:
    """Request a collector reversal or have the owner apply it directly."""
    return payment_service.create_reversal(
        db,
        current_user,
        payment_id,
        payload,
    )


@router.post(
    "/payment-reversals/{reversal_id}/decision",
    response_model=ReversalSummary,
)
def post_reversal_decision(
    reversal_id: UUID,
    payload: ReversalDecision,
    current_user: LenderOwner,
    db: DbSession,
) -> ReversalSummary:
    """Approve or reject a collector's reversal request."""
    return payment_service.decide_reversal(
        db,
        current_user,
        reversal_id,
        payload,
    )


@router.get(
    "/borrowers/{borrower_id}/credit-balance",
    response_model=CreditBalanceSummary,
)
def get_credit_balance(
    borrower_id: UUID,
    current_user: BorrowerReader,
    db: DbSession,
) -> CreditBalanceSummary:
    """Return the available BOB credit balance of a borrower."""
    return payment_service.credit_balance(db, current_user, borrower_id)


@router.post(
    "/borrowers/{borrower_id}/credit-applications",
    response_model=CreditApplicationSummary,
)
def post_credit_application(
    borrower_id: UUID,
    payload: CreditApplicationCreate,
    current_user: LenderStaff,
    db: DbSession,
) -> CreditApplicationSummary:
    """Apply confirmed credit to the selected and subsequent installments."""
    return payment_service.apply_credit(
        db,
        current_user,
        borrower_id,
        payload,
    )
