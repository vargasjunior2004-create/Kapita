"""Extend report snapshots for downloadable reports."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f912ba20cc01"
down_revision: str | None = "d0389b62a415"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("report_snapshots", sa.Column("filters", postgresql.JSONB(), nullable=True))
    op.alter_column("report_snapshot_items", "loan_id", existing_type=postgresql.UUID(), nullable=True)
    op.add_column(
        "report_snapshot_items",
        sa.Column("borrower_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_report_snapshot_items_borrower", "report_snapshot_items", "borrowers",
        ["borrower_id"], ["id"],
    )


def downgrade() -> None:
    op.execute(r"DELETE FROM report_snapshots WHERE metric LIKE 'export\_%' ESCAPE '\'")
    op.drop_constraint("fk_report_snapshot_items_borrower", "report_snapshot_items", type_="foreignkey")
    op.drop_column("report_snapshot_items", "borrower_id")
    op.alter_column("report_snapshot_items", "loan_id", existing_type=postgresql.UUID(), nullable=False)
    op.drop_column("report_snapshots", "filters")
