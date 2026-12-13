"""Add the lender owner mobile phone."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7e3c2f91b64"
down_revision: str | None = "e4b8c1a9d7f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lender_owner_profiles",
        sa.Column("phone", sa.String(20), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("lender_owner_profiles", "phone")
