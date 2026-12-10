"""Add payment idempotency and traceable credit movements.

Revision ID: 8d64f3bc1210
Revises: 2cb564c21d57
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8d64f3bc1210"
down_revision: str | None = "2cb564c21d57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column("idempotency_key", sa.String(length=100), nullable=True),
    )
    op.create_unique_constraint(
        "uq_payments_lender_idempotency_key",
        "payments",
        ["lender_id", "idempotency_key"],
    )
    op.add_column(
        "borrower_credit_transactions",
        sa.Column(
            "reversal_id",
            sa.UUID(),
            sa.ForeignKey("payment_reversals.id"),
            nullable=True,
        ),
    )
    op.add_column(
        "borrower_credit_transactions",
        sa.Column(
            "principal_amount",
            sa.Numeric(14, 2),
            server_default="0.00",
            nullable=False,
        ),
    )
    op.add_column(
        "borrower_credit_transactions",
        sa.Column(
            "interest_amount",
            sa.Numeric(14, 2),
            server_default="0.00",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_credit_transactions_principal",
        "borrower_credit_transactions",
        "principal_amount >= 0",
    )
    op.create_check_constraint(
        "ck_credit_transactions_interest",
        "borrower_credit_transactions",
        "interest_amount >= 0",
    )
    op.create_check_constraint(
        "ck_credit_transactions_components",
        "borrower_credit_transactions",
        "amount = principal_amount + interest_amount "
        "OR (principal_amount = 0 AND interest_amount = 0)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_credit_transactions_components",
        "borrower_credit_transactions",
        type_="check",
    )
    op.drop_constraint(
        "ck_credit_transactions_interest",
        "borrower_credit_transactions",
        type_="check",
    )
    op.drop_constraint(
        "ck_credit_transactions_principal",
        "borrower_credit_transactions",
        type_="check",
    )
    op.drop_column("borrower_credit_transactions", "interest_amount")
    op.drop_column("borrower_credit_transactions", "principal_amount")
    op.drop_column("borrower_credit_transactions", "reversal_id")
    op.drop_constraint(
        "uq_payments_lender_idempotency_key",
        "payments",
        type_="unique",
    )
    op.drop_column("payments", "idempotency_key")
