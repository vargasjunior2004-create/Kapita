"""Track whether an account must change its initial password."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f4a2d9c6e381"
down_revision: str | None = "d9f4b65c2381"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_accounts",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("user_accounts", "must_change_password")
