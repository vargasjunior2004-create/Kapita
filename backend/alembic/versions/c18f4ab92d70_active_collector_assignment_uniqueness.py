"""Prevent duplicate active collector assignments for one loan."""

from collections.abc import Sequence

from alembic import op

revision: str = "c18f4ab92d70"
down_revision: str | None = "4a00b6f93e2e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_collector_assignments_active_loan_collector",
        "collector_assignments",
        ["loan_id", "collector_user_id"],
        unique=True,
        postgresql_where="status = 'ACTIVE'",
    )


def downgrade() -> None:
    op.drop_index(
        "uq_collector_assignments_active_loan_collector",
        table_name="collector_assignments",
    )
