"""Link credit restorations to their original application movement.

Revision ID: 4a00b6f93e2e
Revises: 8d64f3bc1210
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "4a00b6f93e2e"
down_revision: str | None = "8d64f3bc1210"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "borrower_credit_transactions",
        sa.Column(
            "related_credit_transaction_id",
            sa.UUID(),
            sa.ForeignKey("borrower_credit_transactions.id"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "borrower_credit_transactions",
        "related_credit_transaction_id",
    )
