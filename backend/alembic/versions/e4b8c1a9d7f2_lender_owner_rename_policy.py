"""Allow lender owners to rename only their own organization."""

from collections.abc import Sequence

from alembic import op

revision: str = "e4b8c1a9d7f2"
down_revision: str | None = "c6a9d8e13f42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE POLICY tenant_owner_update ON lenders
        FOR UPDATE
        USING (
            (SELECT kapita_mode()) = 'tenant'
            AND id = (SELECT kapita_lender_id())
            AND (SELECT kapita_role()) = 'LENDER_OWNER'
        )
        WITH CHECK (
            (SELECT kapita_mode()) = 'tenant'
            AND id = (SELECT kapita_lender_id())
            AND (SELECT kapita_role()) = 'LENDER_OWNER'
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_owner_update ON lenders")
