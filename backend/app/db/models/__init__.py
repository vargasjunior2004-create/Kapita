"""Import all ORM models so metadata is complete for Alembic."""

from app.db.models.audit import AuditEvent
from app.db.models.borrower import (
    Borrower,
    BorrowerCreditBalance,
    BorrowerCreditTransaction,
    BorrowerPortalAccount,
)
from app.db.models.calendar import CalendarException
from app.db.models.cash_settlement import (
    CashPaymentReview,
    CashSettlement,
    CashSettlementDelivery,
    CashSettlementItem,
)
from app.db.models.collection import CollectorAssignment
from app.db.models.condonation import Condonation
from app.db.models.lender import Lender
from app.db.models.lender_owner_profile import LenderOwnerProfile
from app.db.models.loan import Installment, Loan, LoanOriginalTerms, LoanScheduleVersion
from app.db.models.login_attempt import LoginAttempt
from app.db.models.payment import (
    Payment,
    PaymentAllocation,
    PaymentExcessResolution,
    PaymentReversal,
    ReversalAllocation,
)
from app.db.models.report_snapshot import ReportSnapshot, ReportSnapshotItem
from app.db.models.user import AuthSession, Role, UserAccount, UserRole

__all__ = [
    "AuditEvent",
    "AuthSession",
    "Borrower",
    "BorrowerCreditBalance",
    "BorrowerCreditTransaction",
    "BorrowerPortalAccount",
    "CalendarException",
    "CashPaymentReview",
    "CashSettlement",
    "CashSettlementDelivery",
    "CashSettlementItem",
    "CollectorAssignment",
    "Condonation",
    "Installment",
    "Lender",
    "LenderOwnerProfile",
    "LoginAttempt",
    "Loan",
    "LoanOriginalTerms",
    "LoanScheduleVersion",
    "Payment",
    "PaymentAllocation",
    "PaymentExcessResolution",
    "PaymentReversal",
    "ReversalAllocation",
    "ReportSnapshot",
    "ReportSnapshotItem",
    "Role",
    "UserAccount",
    "UserRole",
]
