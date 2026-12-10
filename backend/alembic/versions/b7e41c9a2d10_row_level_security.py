"""Enable PostgreSQL row level security.

The API sets ``app.mode``, ``app.user_id``, ``app.lender_id`` and ``app.role``
per transaction. Modes:

* ``auth``: login/refresh and identity resolution; only identity tables.
* ``tenant``: lender owner, collector or borrower, scoped to one lender.
* ``platform``: platform admin; organization metadata and owner accounts only.

Without context, the runtime role sees nothing. Table owners are not forced, so
migrations and maintenance run as the owner and bypass policies.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7e41c9a2d10"
down_revision: str | None = "91d5b7f438a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "kapita_app"

MODE = "(SELECT kapita_mode())"
ROLE = "(SELECT kapita_role())"
USER_ID = "(SELECT kapita_user_id())"
LENDER_ID = "(SELECT kapita_lender_id())"
OWNER = f"{ROLE} = 'LENDER_OWNER'"

# Tables carrying a NOT NULL lender_id; fully isolated per organization.
TENANT_TABLES = (
    "borrowers",
    "borrower_portal_accounts",
    "borrower_credit_balances",
    "borrower_credit_transactions",
    "cash_payment_reviews",
    "cash_settlements",
    "collector_assignments",
    "condonations",
    "installments",
    "loans",
    "payment_allocations",
    "payment_excess_resolutions",
    "payment_reversals",
    "payments",
    "report_snapshots",
)

# child table -> (foreign key column, parent table)
CHILD_TABLES = {
    "loan_original_terms": ("loan_id", "loans"),
    "loan_schedule_versions": ("loan_id", "loans"),
    "cash_settlement_items": ("settlement_id", "cash_settlements"),
    "cash_settlement_deliveries": ("settlement_id", "cash_settlements"),
    "report_snapshot_items": ("snapshot_id", "report_snapshots"),
    "reversal_allocations": ("reversal_id", "payment_reversals"),
}

# Restrictive role narrowing inside a tenant (owners keep the whole portfolio).
# Collectors keep database-level visibility of loans they were ever assigned to,
# because their history lists past collections; active assignments are enforced
# by the application.
ROLE_SCOPE = {
    "loans": (
        f"{OWNER} OR ({ROLE} = 'COLLECTOR' AND EXISTS ("
        "SELECT 1 FROM collector_assignments a WHERE a.loan_id = loans.id "
        f"AND a.collector_user_id = {USER_ID})) "
        f"OR ({ROLE} = 'BORROWER' AND loans.borrower_id = ("
        "SELECT p.borrower_id FROM borrower_portal_accounts p "
        f"WHERE p.user_account_id = {USER_ID}))"
    ),
    "borrowers": (
        f"{OWNER} OR ({ROLE} = 'COLLECTOR' AND EXISTS ("
        "SELECT 1 FROM loans l WHERE l.borrower_id = borrowers.id)) "
        f"OR ({ROLE} = 'BORROWER' AND borrowers.id = ("
        "SELECT p.borrower_id FROM borrower_portal_accounts p "
        f"WHERE p.user_account_id = {USER_ID}))"
    ),
    "installments": f"{OWNER} OR installments.loan_id IN (SELECT id FROM loans)",
    "payments": (
        f"{OWNER} OR payments.registered_by_user_id = {USER_ID} "
        "OR payments.loan_id IN (SELECT id FROM loans)"
    ),
    "condonations": f"{OWNER} OR condonations.loan_id IN (SELECT id FROM loans)",
    "payment_allocations": (
        f"{OWNER} OR payment_allocations.payment_id IN (SELECT id FROM payments)"
    ),
    "payment_excess_resolutions": (
        f"{OWNER} OR payment_excess_resolutions.payment_id IN (SELECT id FROM payments)"
    ),
    "payment_reversals": f"{OWNER} OR payment_reversals.payment_id IN (SELECT id FROM payments)",
    "cash_payment_reviews": (
        f"{OWNER} OR cash_payment_reviews.payment_id IN (SELECT id FROM payments)"
    ),
    "borrower_credit_balances": (
        f"{OWNER} OR borrower_credit_balances.borrower_id IN (SELECT id FROM borrowers)"
    ),
    "borrower_credit_transactions": (
        f"{OWNER} OR borrower_credit_transactions.credit_balance_id "
        "IN (SELECT id FROM borrower_credit_balances)"
    ),
    "borrower_portal_accounts": (
        f"{ROLE} IN ('LENDER_OWNER', 'COLLECTOR') "
        f"OR borrower_portal_accounts.user_account_id = {USER_ID}"
    ),
    "collector_assignments": (
        f"{OWNER} OR collector_assignments.collector_user_id = {USER_ID}"
    ),
    "cash_settlements": f"{OWNER} OR cash_settlements.collector_user_id = {USER_ID}",
    "report_snapshots": f"{OWNER} OR report_snapshots.user_id = {USER_ID}",
}

OWNER_ACCOUNT = (
    "user_accounts.lender_id IS NULL OR (SELECT kapita_account_is_owner_or_new("
    "user_accounts.id))"
)
ALL_TABLES = (
    "audit_events",
    "auth_sessions",
    "calendar_exceptions",
    "lender_owner_profiles",
    "lenders",
    "login_attempts",
    "roles",
    "user_accounts",
    "user_roles",
    *TENANT_TABLES,
    *CHILD_TABLES,
)

READ_ONLY_TABLES = ("roles",)
APPEND_ONLY_TABLES = ("audit_events",)


def _policy(
    table: str,
    name: str,
    *,
    command: str = "ALL",
    using: str | None = None,
    check: str | None = None,
    restrictive: bool = False,
) -> None:
    kind = "AS RESTRICTIVE " if restrictive else ""
    sql = f'CREATE POLICY {name} ON "{table}" {kind}FOR {command}'
    if using is not None:
        sql += f" USING ({using})"
    if check is not None:
        sql += f" WITH CHECK ({check})"
    op.execute(sql)


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION kapita_mode() RETURNS text LANGUAGE sql STABLE AS
        $$ SELECT nullif(current_setting('app.mode', true), '') $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION kapita_role() RETURNS text LANGUAGE sql STABLE AS
        $$ SELECT nullif(current_setting('app.role', true), '') $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION kapita_user_id() RETURNS uuid LANGUAGE sql STABLE AS
        $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION kapita_lender_id() RETURNS uuid LANGUAGE sql STABLE AS
        $$ SELECT nullif(current_setting('app.lender_id', true), '')::uuid $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION kapita_lender_active() RETURNS boolean LANGUAGE sql STABLE AS
        $$ SELECT EXISTS (
            SELECT 1 FROM lenders
            WHERE id = kapita_lender_id() AND status = 'ACTIVE'
        ) $$
        """
    )

    op.execute(
        """
        CREATE FUNCTION kapita_account_is_owner_or_new(account_id uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS
        $$ SELECT NOT EXISTS (SELECT 1 FROM user_roles WHERE user_id = account_id)
            OR EXISTS (
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = account_id
                  AND r.code IN ('LENDER_OWNER', 'PLATFORM_ADMIN')
            ) $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION kapita_revoke_lender_access(target_lender uuid)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS
        $$
        BEGIN
            IF kapita_mode() IS DISTINCT FROM 'platform' THEN
                RAISE EXCEPTION 'only platform administrators can revoke organization access'
                    USING ERRCODE = '42501';
            END IF;
            UPDATE user_accounts SET token_version = token_version + 1
                WHERE lender_id = target_lender;
            UPDATE auth_sessions SET revoked_at = now()
                WHERE revoked_at IS NULL
                  AND user_id IN (SELECT id FROM user_accounts WHERE lender_id = target_lender);
        END
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION kapita_revoke_lender_access(uuid) FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION kapita_account_is_owner_or_new(uuid) FROM PUBLIC")

    for table in ALL_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')

    tenant = f"{MODE} = 'tenant'"
    active = f"{MODE} <> 'tenant' OR (SELECT kapita_lender_active())"

    for table in TENANT_TABLES:
        scope = f"{tenant} AND lender_id = {LENDER_ID}"
        _policy(table, "tenant_isolation", using=scope, check=scope)
        _policy(table, "lender_active", using=active, restrictive=True)
        if table in ROLE_SCOPE:
            scoped = f"{MODE} <> 'tenant' OR ({ROLE_SCOPE[table]})"
            _policy(table, "role_scope", using=scoped, restrictive=True)

    for table, (column, parent) in CHILD_TABLES.items():
        scope = (
            f"{tenant} AND EXISTS (SELECT 1 FROM {parent} p WHERE p.id = {table}.{column})"
        )
        _policy(table, "tenant_via_parent", using=scope, check=scope)

    # Reference data.
    _policy("roles", "read_reference", command="SELECT", using="true")

    # Organizations.
    _policy("lenders", "auth_read", command="SELECT", using=f"{MODE} = 'auth'")
    _policy("lenders", "tenant_read", command="SELECT", using=f"{tenant} AND id = {LENDER_ID}")
    _policy("lenders", "platform_manage", using=f"{MODE} = 'platform'", check=f"{MODE} = 'platform'")

    # Accounts.
    _policy(
        "user_accounts",
        "auth_access",
        command="SELECT",
        using=f"{MODE} = 'auth'",
    )
    _policy(
        "user_accounts",
        "auth_update",
        command="UPDATE",
        using=f"{MODE} = 'auth'",
        check=f"{MODE} = 'auth'",
    )
    scope = f"{tenant} AND lender_id = {LENDER_ID}"
    _policy("user_accounts", "tenant_isolation", using=scope, check=scope)
    _policy("user_accounts", "tenant_active", using=active, restrictive=True)
    platform = f"{MODE} = 'platform'"
    _policy(
        "user_accounts",
        "platform_read",
        command="SELECT",
        using=f"{platform} AND (id = {USER_ID} OR ({OWNER_ACCOUNT}))",
    )
    _policy(
        "user_accounts",
        "platform_update",
        command="UPDATE",
        using=(
            f"{platform} AND (id = {USER_ID} OR "
            "(user_accounts.lender_id IS NOT NULL AND (SELECT kapita_account_is_owner_or_new("
            "user_accounts.id))))"
        ),
        check=f"{platform} AND (id = {USER_ID} OR lender_id IS NOT NULL)",
    )
    _policy(
        "user_accounts",
        "platform_create_owner",
        command="INSERT",
        check=f"{platform} AND lender_id IS NOT NULL",
    )

    _policy("user_roles", "auth_read", command="SELECT", using=f"{MODE} = 'auth'")
    scope = f"{tenant} AND lender_id = {LENDER_ID}"
    _policy("user_roles", "tenant_isolation", using=scope, check=scope)
    _policy("user_roles", "tenant_active", using=active, restrictive=True)
    scope = f"{platform} AND (user_id = {USER_ID} OR (SELECT kapita_account_is_owner_or_new(user_id)))"
    _policy("user_roles", "platform_access", using=scope, check=scope)

    _policy(
        "lender_owner_profiles",
        "platform_manage",
        using=platform,
        check=platform,
    )
    _policy(
        "lender_owner_profiles",
        "own_profile",
        command="SELECT",
        using=f"owner_user_id = {USER_ID}",
    )

    # Sessions and login throttling.
    _policy("auth_sessions", "auth_access", using=f"{MODE} = 'auth'", check=f"{MODE} = 'auth'")
    scope = f"{MODE} IN ('tenant', 'platform') AND user_id IN (SELECT id FROM user_accounts)"
    _policy("auth_sessions", "visible_accounts", using=scope, check=scope)
    _policy("login_attempts", "auth_access", using=f"{MODE} = 'auth'", check=f"{MODE} = 'auth'")

    # Audit trail: append-only; platform sees only its own administrative events.
    _policy("audit_events", "auth_insert", command="INSERT", check=f"{MODE} = 'auth'")
    _policy(
        "audit_events",
        "auth_read",
        command="SELECT",
        using=f"{MODE} = 'auth' AND action LIKE 'AUTH\\_%'",
    )
    _policy(
        "audit_events",
        "tenant_read",
        command="SELECT",
        using=f"{tenant} AND lender_id = {LENDER_ID}",
    )
    _policy(
        "audit_events",
        "tenant_insert",
        command="INSERT",
        check=f"{tenant} AND lender_id = {LENDER_ID}",
    )
    _policy(
        "audit_events",
        "platform_read",
        command="SELECT",
        using=(
            f"{platform} AND actor_role = 'PLATFORM_ADMIN' "
            "AND entity_type IN ('lender', 'user_account')"
        ),
    )
    _policy(
        "audit_events",
        "platform_insert",
        command="INSERT",
        check=f"{platform} AND actor_role = 'PLATFORM_ADMIN'",
    )

    # Calendar: platform-wide rows are readable references.
    _policy(
        "calendar_exceptions",
        "read_reference",
        command="SELECT",
        using=f"{MODE} IN ('tenant', 'platform') AND lender_id IS NULL",
    )
    scope = f"{tenant} AND lender_id = {LENDER_ID}"
    _policy("calendar_exceptions", "tenant_isolation", using=scope, check=scope)
    _policy("calendar_exceptions", "tenant_active", using=active, restrictive=True)

    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOSUPERUSER NOBYPASSRLS;
            END IF;
        END
        $$
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(
        f"GRANT EXECUTE ON FUNCTION kapita_mode(), kapita_role(), kapita_user_id(), "
        f"kapita_lender_id(), kapita_lender_active(), kapita_account_is_owner_or_new(uuid), "
        f"kapita_revoke_lender_access(uuid) TO {APP_ROLE}"
    )
    for table in ALL_TABLES:
        if table in READ_ONLY_TABLES:
            privileges = "SELECT"
        elif table in APPEND_ONLY_TABLES:
            privileges = "SELECT, INSERT"
        else:
            privileges = "SELECT, INSERT, UPDATE, DELETE"
        op.execute(f'GRANT {privileges} ON "{table}" TO {APP_ROLE}')


def downgrade() -> None:
    for table in ALL_TABLES:
        op.execute(f'REVOKE ALL ON "{table}" FROM {APP_ROLE}')
    op.execute(f"REVOKE ALL ON SCHEMA public FROM {APP_ROLE}")
    op.execute(
        "REVOKE EXECUTE ON FUNCTION kapita_mode(), kapita_role(), kapita_user_id(), "
        f"kapita_lender_id(), kapita_lender_active(), kapita_account_is_owner_or_new(uuid), "
        f"kapita_revoke_lender_access(uuid) FROM {APP_ROLE}"
    )
    for table in ALL_TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    op.execute(
        """
        DO $$
        DECLARE policy record;
        BEGIN
            FOR policy IN
                SELECT schemaname, tablename, policyname FROM pg_policies
                WHERE schemaname = 'public'
            LOOP
                EXECUTE format('DROP POLICY %I ON %I.%I',
                    policy.policyname, policy.schemaname, policy.tablename);
            END LOOP;
        END
        $$
        """
    )
    for function in (
        "kapita_revoke_lender_access(uuid)",
        "kapita_account_is_owner_or_new(uuid)",
        "kapita_lender_active()",
        "kapita_lender_id()",
        "kapita_user_id()",
        "kapita_role()",
        "kapita_mode()",
    ):
        op.execute(f"DROP FUNCTION {function}")
