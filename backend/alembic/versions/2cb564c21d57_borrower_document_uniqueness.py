"""borrower document uniqueness

Revision ID: 2cb564c21d57
Revises: 2fac0d75553e
Create Date: 2026-12-02 00:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '2cb564c21d57'
down_revision: str | None = '2fac0d75553e'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Canonicalize existing identity documents before enforcing uniqueness.
    op.execute(
        "UPDATE borrowers "
        "SET document_number = NULLIF(upper(trim(document_number)), '') "
        "WHERE document_number IS NOT NULL"
    )
    op.drop_index('ix_borrowers_lender_document', table_name='borrowers')
    op.create_index(
        'ix_borrowers_lender_document',
        'borrowers',
        ['lender_id', 'document_number'],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index('ix_borrowers_lender_document', table_name='borrowers')
    op.create_index(
        'ix_borrowers_lender_document',
        'borrowers',
        ['lender_id', 'document_number'],
        unique=False,
    )
