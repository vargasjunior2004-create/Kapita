"""Seed deterministic synthetic data for the backup/restore drill.

Run inside the backend container against a disposable database:

    DRILL_DATABASE_URL=postgresql+psycopg://... python scripts/drill_seed.py

The script uses the production service layer, so loans, installments, payments,
allocations, credit balances, portal accounts, assignments and audit events are
created exactly as the API would create them.
"""

from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.identity import load_current_user
from app.db.models.loan import Installment
from app.db.seed import seed_platform_admin, seed_roles
from app.schemas.borrowers import BorrowerCreate, BorrowerPortalAccountCreate
from app.schemas.lenders import LenderCreate
from app.schemas.loans import LoanCreate
from app.schemas.payments import PaymentCreate
from app.schemas.users import UserCreate
from app.services.accounts import create_collector, create_lender_with_owner
from app.services.borrowers import create_borrower, provision_portal_account
from app.services.collections import assign_collector
from app.services.loans import create_loan
from app.services.payments import credit_balance, register_payment

ADMIN_EMAIL = "drill-admin@example.com"
ADMIN_PASSWORD = "DrillAdminPassword123!"
OWNER_PASSWORD = "OwnerPassword123!"
PORTAL_PASSWORD = "BorrowerPassword123!"
COLLECTOR_PASSWORD = "CollectorPassword123!"


def _first_installment(db: Session, loan_id: object) -> Installment:
    installment = db.scalar(
        select(Installment)
        .where(Installment.loan_id == loan_id)
        .order_by(Installment.installment_number)
    )
    if installment is None:
        raise RuntimeError("The generated loan has no installments.")
    return installment


def main() -> None:
    url = os.environ["DRILL_DATABASE_URL"]
    engine = create_engine(url)
    with Session(engine, expire_on_commit=False) as db:
        seed_roles(db)
        admin = seed_platform_admin(db, ADMIN_EMAIL, ADMIN_PASSWORD)
        admin.must_change_password = False
        db.commit()
        db.refresh(admin)
        admin_ctx = load_current_user(db, admin)

        lender_a, owner_a = create_lender_with_owner(
            db,
            admin_ctx,
            LenderCreate(
                name="Drill Norte",
                slug="drill-norte",
                owner_email="owner-norte@example.com",
                owner_full_name="Propietario Norte",
                owner_password=OWNER_PASSWORD,
            ),
        )
        lender_b, owner_b = create_lender_with_owner(
            db,
            admin_ctx,
            LenderCreate(
                name="Drill Sur",
                slug="drill-sur",
                owner_email="owner-sur@example.com",
                owner_full_name="Propietario Sur",
                owner_password=OWNER_PASSWORD,
            ),
        )
        owner_a_ctx = load_current_user(db, owner_a)
        owner_b_ctx = load_current_user(db, owner_b)

        borrower_a = create_borrower(
            db,
            owner_a_ctx,
            BorrowerCreate(
                full_name="Ana Drill",
                document_number="DRILL-A",
                email="ana-drill@example.com",
                phone="70000001",
                address="La Paz",
            ),
        )
        borrower_b = create_borrower(
            db,
            owner_b_ctx,
            BorrowerCreate(
                full_name="Luis Drill",
                document_number="DRILL-B",
                email="luis-drill@example.com",
                phone="70000002",
                address="Santa Cruz",
            ),
        )

        loan_a = create_loan(
            db,
            owner_a_ctx,
            LoanCreate(
                borrower_id=borrower_a.id,
                principal_amount=Decimal("1000.00"),
                total_rate_percent=Decimal("15.0000"),
                term_count=24,
                frequency_type="DAILY",
                frequency_config={},
                start_date=date(2026, 1, 1),
            ),
        )
        loan_b = create_loan(
            db,
            owner_b_ctx,
            LoanCreate(
                borrower_id=borrower_b.id,
                principal_amount=Decimal("2000.00"),
                total_rate_percent=Decimal("10.0000"),
                term_count=12,
                frequency_type="WEEKLY",
                frequency_config={},
                start_date=date(2026, 2, 1),
            ),
        )

        installment_a = _first_installment(db, loan_a.id)
        installment_b = _first_installment(db, loan_b.id)
        payment_a = register_payment(
            db,
            owner_a_ctx,
            loan_a.id,
            PaymentCreate(
                installment_id=installment_a.id,
                amount_received=Decimal("100.00"),
                payment_method="EFECTIVO",
            ),
        )
        payment_b = register_payment(
            db,
            owner_b_ctx,
            loan_b.id,
            PaymentCreate(
                installment_id=installment_b.id,
                amount_received=Decimal("20.00"),
                payment_method="TRANSFERENCIA",
            ),
        )

        provision_portal_account(
            db,
            owner_a_ctx,
            borrower_a.id,
            BorrowerPortalAccountCreate(
                email="portal-drill@example.com",
                password=PORTAL_PASSWORD,
            ),
        )
        collector = create_collector(
            db,
            owner_a_ctx,
            UserCreate(
                email="collector-drill@example.com",
                full_name="Cobrador Drill",
                password=COLLECTOR_PASSWORD,
                role_code="COLLECTOR",
            ),
        )
        assignment = assign_collector(db, owner_a_ctx, loan_a.id, collector.id)
        balance_a = credit_balance(db, owner_a_ctx, borrower_a.id)

        summary = {
            "lenders": [lender_a.id, lender_b.id],
            "owners": [owner_a.id, owner_b.id],
            "borrowers": [borrower_a.id, borrower_b.id],
            "loans": [loan_a.id, loan_b.id],
            "payments": [payment_a.id, payment_b.id],
            "assignment": assignment.id,
            "credit_balance_a": balance_a.available_balance,
        }
        print(json.dumps(summary, default=str, indent=2))


if __name__ == "__main__":
    main()
