"""Revoke Supabase's default table grants from KAPITA tables."""

from collections.abc import Sequence

from alembic import op

revision: str = "d9f4b65c2381"
down_revision: str | None = "b7e41c9a2d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "alembic_version",
    "audit_events",
    "auth_sessions",
    "borrower_credit_balances",
    "borrower_credit_transactions",
    "borrower_portal_accounts",
    "borrowers",
    "calendar_exceptions",
    "cash_payment_reviews",
    "cash_settlement_deliveries",
    "cash_settlement_items",
    "cash_settlements",
    "collector_assignments",
    "condonations",
    "installments",
    "lender_owner_profiles",
    "lenders",
    "loan_original_terms",
    "loan_schedule_versions",
    "loans",
    "login_attempts",
    "payment_allocations",
    "payment_excess_resolutions",
    "payment_reversals",
    "payments",
    "report_snapshot_items",
    "report_snapshots",
    "reversal_allocations",
    "roles",
    "user_accounts",
    "user_roles",
)


def upgrade() -> None:
    for table in TABLES:
        op.execute(f'REVOKE ALL PRIVILEGES ON TABLE public."{table}" FROM PUBLIC')
        for role in ("anon", "authenticated", "service_role"):
            op.execute(
                f"""
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                        REVOKE ALL PRIVILEGES ON TABLE public."{table}" FROM {role};
                    END IF;
                END
                $$
                """
            )


def downgrade() -> None:
    raise RuntimeError("Cannot restore unknown pre-migration table privileges safely.")
