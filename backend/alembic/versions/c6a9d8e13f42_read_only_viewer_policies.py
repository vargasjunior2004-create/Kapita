"""Prevent read-only lender viewers from writing through PostgreSQL."""

from collections.abc import Sequence

from alembic import op

revision: str = "c6a9d8e13f42"
down_revision: str | None = "f4a2d9c6e381"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CREATE_GUARDS = """
DO $$
DECLARE
    table_name text;
BEGIN
    FOR table_name IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public' AND rowsecurity
    LOOP
        EXECUTE format(
            'CREATE POLICY read_only_insert_guard ON public.%I AS RESTRICTIVE '
            'FOR INSERT WITH CHECK (NOT (SELECT public.kapita_read_only()))',
            table_name
        );
        EXECUTE format(
            'CREATE POLICY read_only_update_guard ON public.%I AS RESTRICTIVE '
            'FOR UPDATE USING (NOT (SELECT public.kapita_read_only())) '
            'WITH CHECK (NOT (SELECT public.kapita_read_only()))',
            table_name
        );
        EXECUTE format(
            'CREATE POLICY read_only_delete_guard ON public.%I AS RESTRICTIVE '
            'FOR DELETE USING (NOT (SELECT public.kapita_read_only()))',
            table_name
        );
    END LOOP;
END
$$;
"""

_DROP_GUARDS = """
DO $$
DECLARE
    table_name text;
BEGIN
    FOR table_name IN
        SELECT DISTINCT tablename
        FROM pg_policies
        WHERE schemaname = 'public'
          AND policyname IN (
              'read_only_insert_guard',
              'read_only_update_guard',
              'read_only_delete_guard'
          )
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS read_only_insert_guard ON public.%I', table_name);
        EXECUTE format('DROP POLICY IF EXISTS read_only_update_guard ON public.%I', table_name);
        EXECUTE format('DROP POLICY IF EXISTS read_only_delete_guard ON public.%I', table_name);
    END LOOP;
END
$$;
"""


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION public.kapita_read_only() RETURNS boolean
        LANGUAGE sql STABLE PARALLEL SAFE AS
        $$ SELECT COALESCE(NULLIF(current_setting('app.read_only', true), '')::boolean, false) $$
        """
    )
    op.execute(_CREATE_GUARDS)


def downgrade() -> None:
    op.execute(_DROP_GUARDS)
    op.execute("DROP FUNCTION public.kapita_read_only()")
