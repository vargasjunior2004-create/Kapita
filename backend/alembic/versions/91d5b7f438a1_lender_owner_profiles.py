"""Store lender owner identity details."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "91d5b7f438a1"
down_revision: str | None = "0e84c2d74b19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lender_owner_profiles",
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("document_number", sa.String(50), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_user_id"),
    )


def downgrade() -> None:
    op.drop_table("lender_owner_profiles")
