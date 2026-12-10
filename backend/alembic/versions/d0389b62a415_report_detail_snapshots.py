"""Add short-lived report detail snapshots."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d0389b62a415"
down_revision: str | None = "c18f4ab92d70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "report_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "lender_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("lenders.id"), nullable=False
        ),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"),
            nullable=False,
        ),
        sa.Column("metric", sa.String(30), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_snapshots_expires_at", "report_snapshots", ["expires_at"])
    op.create_table(
        "report_snapshot_items",
        sa.Column(
            "snapshot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("report_snapshots.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column(
            "loan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loans.id"), nullable=False
        ),
        sa.Column("contribution", sa.Numeric(14, 2), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("report_snapshot_items")
    op.drop_index("ix_report_snapshots_expires_at", table_name="report_snapshots")
    op.drop_table("report_snapshots")
