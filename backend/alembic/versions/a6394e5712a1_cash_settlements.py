"""Add auditable cash settlements without changing borrower payments."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a6394e5712a1"
down_revision: str | None = "f912ba20cc01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    money = sa.Numeric(14, 2)
    op.create_table(
        "cash_settlements",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("lender_id", uuid, sa.ForeignKey("lenders.id"), nullable=False),
        sa.Column("collector_user_id", uuid, sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("expected_amount", money, nullable=False),
        sa.Column("initial_delivered_amount", money, nullable=False),
        sa.Column("initial_observation", sa.Text()),
        sa.Column("initial_shortfall_justification", sa.Text()),
        sa.Column("shortfall_justification", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("observation", sa.Text()),
        sa.Column("confirmed_by_user_id", uuid, sa.ForeignKey("user_accounts.id")),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("expected_amount >= 0", name="ck_cash_settlement_expected"),
        sa.CheckConstraint(
            "initial_delivered_amount >= 0", name="ck_cash_settlement_initial_delivery"
        ),
        sa.CheckConstraint(
            "status IN ('SUBMITTED', 'OBSERVED', 'CONFIRMED')", name="ck_cash_settlement_status"
        ),
    )
    op.create_index(
        "ix_cash_settlements_lender_collector_date",
        "cash_settlements",
        ["lender_id", "collector_user_id", "settlement_date"],
    )
    op.create_table(
        "cash_settlement_items",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("settlement_id", uuid, sa.ForeignKey("cash_settlements.id"), nullable=False),
        sa.Column("payment_id", uuid, sa.ForeignKey("payments.id"), nullable=False, unique=True),
        sa.Column("medium", sa.String(20), nullable=False),
        sa.Column("expected_amount", money, nullable=False),
        sa.Column("accounting_amount", money, nullable=False),
        sa.Column("reversal_ids", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint(
            "expected_amount >= 0 AND accounting_amount >= 0", name="ck_cash_item_amounts"
        ),
        sa.CheckConstraint("medium IN ('CASH', 'ELECTRONIC')", name="ck_cash_item_medium"),
        sa.CheckConstraint(
            "medium = 'CASH' OR expected_amount = 0", name="ck_cash_item_electronic_no_cash"
        ),
    )
    op.create_index(
        "ix_cash_settlement_items_settlement", "cash_settlement_items", ["settlement_id"]
    )
    op.create_table(
        "cash_settlement_deliveries",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("settlement_id", uuid, sa.ForeignKey("cash_settlements.id"), nullable=False),
        sa.Column("amount", money, nullable=False),
        sa.Column("registered_by_user_id", uuid, sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("amount > 0", name="ck_cash_delivery_amount"),
    )
    op.create_index(
        "ix_cash_deliveries_settlement", "cash_settlement_deliveries", ["settlement_id"]
    )
    op.create_table(
        "cash_payment_reviews",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("lender_id", uuid, sa.ForeignKey("lenders.id"), nullable=False),
        sa.Column("payment_id", uuid, sa.ForeignKey("payments.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("medium", sa.String(20), nullable=False),
        sa.Column("verified_cash_received", money),
        sa.Column("reversal_ids", postgresql.JSONB(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("reviewed_by_user_id", uuid, sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("medium IN ('CASH', 'ELECTRONIC')", name="ck_cash_review_medium"),
        sa.UniqueConstraint("payment_id", "version", name="uq_cash_review_payment_version"),
        sa.CheckConstraint(
            "verified_cash_received IS NULL OR verified_cash_received >= 0",
            name="ck_cash_review_received",
        ),
    )
    op.create_index(
        "ix_cash_reviews_payment_created", "cash_payment_reviews", ["payment_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("cash_payment_reviews")
    op.drop_table("cash_settlement_deliveries")
    op.drop_table("cash_settlement_items")
    op.drop_table("cash_settlements")
