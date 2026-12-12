# Row level security (RLS)

KAPITA authenticates users itself (JWT), not with Supabase Auth, so PostgreSQL policies rely on a context that
FastAPI sets per transaction from the **verified** identity (`app/db/session.py`, `app/api/deps.py`):

| Setting | Meaning |
| --- | --- |
| `app.mode` | `auth` (login/refresh, default), `tenant` (owner/viewer/collector/borrower), `platform` (platform admin) |
| `app.user_id`, `app.lender_id`, `app.role` | Verified identity of the request |
| `app.read_only` | `true` for the lender viewer; restrictive policies deny INSERT, UPDATE and DELETE |

Without context the runtime role sees nothing. The viewer write guards are added by
`backend/alembic/versions/c6a9d8e13f42_read_only_viewer_policies.py`; the base policies are in
`backend/alembic/versions/b7e41c9a2d10_row_level_security.py`.

## Database roles

| Role | Used by | Notes |
| --- | --- | --- |
| Owner (`appcredito` locally, `postgres` in Supabase) | Alembic, bootstrap seed | `MIGRATION_DATABASE_URL`; bypasses policies; never used by the API |
| `kapita_app` | FastAPI runtime | `DATABASE_URL`; `NOSUPERUSER NOBYPASSRLS`; created `NOLOGIN` by the migration |

After migrating a new database, an administrator enables login once (choose a strong password, never commit it):

```sql
ALTER ROLE kapita_app LOGIN PASSWORD '<strong password>';
```

In production the API entrypoint does not run migrations or seed data. Run Alembic
and the bootstrap seed separately with the owner connection before starting the API;
the long-running API should receive only the restricted runtime connection. Confirm
the database and take an appropriate backup before applying migrations.

The migration `d9f4b65c2381` removes table privileges granted by Supabase defaults to
`PUBLIC`, `anon`, `authenticated`, and `service_role` on the KAPITA tables and Alembic
version table. In particular, RLS does not protect against `TRUNCATE`. These roles
must not access KAPITA tables directly; the API uses `kapita_app`. This migration
cannot safely restore unknown previous grants on downgrade. Review grants for every
new table migration: Supabase default privileges still apply to future objects.

## Rules

- **Tenant tables**: rows only where `lender_id` equals the verified lender. Child tables follow their parent.
- **Lender viewer**: uses the viewer's verified `lender_id` for tenant reads. The API sets `app.read_only=true`; restrictive INSERT/UPDATE/DELETE policies enforce read-only access in PostgreSQL even if an endpoint check is missed.
- **Collector**: loans they were ever assigned to, their borrowers, payments they registered, own settlements and snapshots.
  Active-assignment checks stay in the application.
- **Borrower**: own borrower, loans and portal account only.
- **Platform admin**: organizations, lender-owner accounts/profiles and its own administrative audit events.
  No access to borrowers, loans, payments, balances, settlements, reports or collector/borrower accounts.
  Suspension revokes all organization sessions through `kapita_revoke_lender_access`, a definer function that only runs in `platform` mode.
- **Suspended organization**: restrictive policies return no rows to its users.
- **Audit**: append-only for the runtime role (no UPDATE/DELETE).

## Verification

`backend/tests/conftest.py` builds the test database with the real migrations and runs the API as `kapita_app`,
so the whole suite exercises RLS. `backend/tests/test_rls.py` checks isolation directly in SQL and
`backend/tests/test_isolation_matrix.py` checks cross-tenant identifiers against every operational endpoint.
These tests run in the local suite and are not copied into the backend Docker image.

On 2026-12-10 the full suite passed with **170 tests** in PostgreSQL 16, and an automated
backup/restore drill confirmed the same RLS rules on a restored database. On 2026-12-12,
the new viewer write guards passed focused API and direct-SQL tests on an isolated local
PostgreSQL database. A subsequent local backup/restore drill also passed at revision
`c6a9d8e13f42`. The new migration has not yet been applied in staging or the demo project.
See [Phase 11 validation](phase-11/isolation-and-backup-validation.md).
