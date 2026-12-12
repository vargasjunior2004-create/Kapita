"""Verify a restored Kapita database against the backup source.

Run inside the backend container after ``pg_restore``:

    DRILL_SOURCE_DATABASE_URL=... \
    DRILL_RESTORE_DATABASE_URL=... \
    DRILL_RUNTIME_DATABASE_URL=... \
    python scripts/drill_verify.py

Checks performed:
- Alembic revision and row counts match the source for every mapped table.
- Known synthetic loan, payment, credit, portal and assignment values survived.
- Financial invariants hold on the restored data.
- Row level security isolates both organizations and hides financial data from
  the platform administrator.
- The API can authenticate against the restored database and rejects
  cross-tenant identifiers.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401  (register all mapped tables)
from app.db.base import Base
from app.db.session import RlsContext, get_db, set_rls_context
from app.main import create_app

TABLES = [table.name for table in Base.metadata.sorted_tables]
ADMIN_EMAIL = "drill-admin@example.com"
ADMIN_PASSWORD = "DrillAdminPassword123!"
OWNER_PASSWORD = "OwnerPassword123!"
PORTAL_PASSWORD = "BorrowerPassword123!"


@dataclass
class Checks:
    """Small pass/fail recorder for a human-readable drill report."""

    passed: int = 0
    failures: list[str] = field(default_factory=list)

    def check(self, name: str, condition: bool, detail: str = "") -> None:
        if condition:
            self.passed += 1
        else:
            self.failures.append(f"{name}: {detail}" if detail else name)


def _scalar(connection: Any, sql: str, **params: Any) -> Any:
    return connection.scalar(text(sql), params)


def _counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {
            table: int(_scalar(connection, f'SELECT count(*) FROM "{table}"'))
            for table in TABLES
        }


def _login(client: TestClient, email: str, password: str, slug: str | None = None) -> str:
    payload: dict[str, Any] = {"email": email, "password": password}
    if slug is not None:
        payload["lender_slug"] = slug
    response = client.post("/api/v1/auth/login", json=payload)
    if response.status_code != 200:
        raise RuntimeError(f"Login failed for {email}: {response.status_code} {response.text}")
    return str(response.json()["access_token"])


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _rls_scalar(
    engine: Engine,
    context: RlsContext | None,
    sql: str,
    **params: Any,
) -> Any:
    with Session(engine) as session:
        if context is not None:
            set_rls_context(session, context)
        return session.execute(text(sql), params).scalar()


def _expected_invariants(connection: Any) -> dict[str, int]:
    queries = {
        "loan_total_mismatch": (
            "SELECT count(*) FROM loans "
            "WHERE total_payable <> principal_amount + interest_total"
        ),
        "installment_total_mismatch": (
            "SELECT count(*) FROM installments "
            "WHERE principal_scheduled + interest_scheduled <> total_scheduled"
        ),
        "installment_principal_mismatch": (
            "SELECT count(*) FROM installments "
            "WHERE principal_paid + principal_condoned + principal_balance "
            "<> principal_scheduled"
        ),
        "installment_interest_mismatch": (
            "SELECT count(*) FROM installments "
            "WHERE interest_paid + interest_condoned + interest_balance "
            "<> interest_scheduled"
        ),
        "allocation_split_mismatch": (
            "SELECT count(*) FROM payment_allocations "
            "WHERE principal_amount + interest_amount <> amount_total"
        ),
        "non_positive_payment": (
            "SELECT count(*) FROM payments WHERE amount_received <= 0"
        ),
        "non_positive_allocation": (
            "SELECT count(*) FROM payment_allocations WHERE amount_total <= 0"
        ),
        "negative_credit_balance": (
            "SELECT count(*) FROM borrower_credit_balances WHERE available_balance < 0"
        ),
        "credit_balance_mismatch": (
            "SELECT count(*) FROM ("
            "  SELECT b.id, b.available_balance,"
            "    COALESCE(SUM(CASE"
            "      WHEN t.type = 'CREDIT_FROM_EXCESS' THEN t.amount"
            "      WHEN t.type = 'RESTORE_FROM_REVERSAL' THEN t.amount"
            "      WHEN t.type IN ('APPLY_TO_INSTALLMENT', 'REVERSAL') THEN -t.amount"
            "      ELSE 0 END), 0) AS computed"
            "  FROM borrower_credit_balances b"
            "  LEFT JOIN borrower_credit_transactions t"
            "    ON t.credit_balance_id = b.id"
            "  GROUP BY b.id, b.available_balance"
            ") AS movement WHERE available_balance <> computed"
        ),
    }
    return {name: int(_scalar(connection, sql)) for name, sql in queries.items()}


def main() -> None:
    source_url = os.environ["DRILL_SOURCE_DATABASE_URL"]
    restore_url = os.environ["DRILL_RESTORE_DATABASE_URL"]
    runtime_url = os.environ["DRILL_RUNTIME_DATABASE_URL"]

    source_engine = create_engine(source_url)
    restore_engine = create_engine(restore_url)
    runtime_engine = create_engine(runtime_url)
    checks = Checks()

    try:
        source_counts = _counts(source_engine)
        restore_counts = _counts(restore_engine)
        for table in TABLES:
            checks.check(
                f"row count {table}",
                source_counts[table] == restore_counts[table],
                f"{source_counts[table]} != {restore_counts[table]}",
            )

        with source_engine.connect() as source, restore_engine.connect() as restore:
            source_revision = _scalar(source, "SELECT version_num FROM alembic_version")
            restore_revision = _scalar(restore, "SELECT version_num FROM alembic_version")
            checks.check(
                "alembic revision",
                source_revision == restore_revision,
                f"{source_revision} != {restore_revision}",
            )

            loan = restore.execute(
                text(
                    "SELECT l.id, l.principal_amount, l.interest_total, l.total_payable, "
                    "       l.term_count, "
                    "       (SELECT count(*) FROM installments i WHERE i.loan_id = l.id) "
                    "         AS installment_count "
                    "FROM loans l JOIN lenders le ON le.id = l.lender_id "
                    "WHERE le.slug = 'drill-norte'"
                )
            ).mappings().one()
            checks.check("loan principal", loan["principal_amount"] == Decimal("1000.00"))
            checks.check("loan interest", loan["interest_total"] == Decimal("150.00"))
            checks.check("loan total", loan["total_payable"] == Decimal("1150.00"))
            checks.check("loan term", loan["term_count"] == 24)
            checks.check("loan installments", loan["installment_count"] == 24)

            payment_amounts = {
                row["slug"]: row["amount"]
                for row in restore.execute(
                    text(
                        "SELECT le.slug, p.amount_received AS amount "
                        "FROM payments p JOIN lenders le ON le.id = p.lender_id"
                    )
                ).mappings()
            }
            checks.check(
                "north payment",
                payment_amounts.get("drill-norte") == Decimal("100.00"),
                str(payment_amounts.get("drill-norte")),
            )
            checks.check(
                "south payment",
                payment_amounts.get("drill-sur") == Decimal("20.00"),
                str(payment_amounts.get("drill-sur")),
            )

            credit = _scalar(
                restore,
                "SELECT b.available_balance "
                "FROM borrower_credit_balances b JOIN lenders le ON le.id = b.lender_id "
                "WHERE le.slug = 'drill-norte'",
            )
            checks.check("credit balance", credit == Decimal("52.08"), str(credit))

            portal_count = _scalar(
                restore,
                "SELECT count(*) FROM borrower_portal_accounts a "
                "JOIN lenders le ON le.id = a.lender_id WHERE le.slug = 'drill-norte'",
            )
            checks.check("portal account", portal_count == 1, str(portal_count))
            assignment_count = _scalar(
                restore,
                "SELECT count(*) FROM collector_assignments a "
                "JOIN lenders le ON le.id = a.lender_id "
                "WHERE le.slug = 'drill-norte' AND a.status = 'ACTIVE'",
            )
            checks.check("active assignment", assignment_count == 1, str(assignment_count))
            audit_count = _scalar(restore, "SELECT count(*) FROM audit_events")
            checks.check("audit events", int(audit_count) > 0, str(audit_count))

            invariants = _expected_invariants(restore)
            for name, failures in invariants.items():
                checks.check(name, failures == 0, str(failures))

            select_privilege = _scalar(
                restore,
                "SELECT has_table_privilege('kapita_app', 'public.loans', 'SELECT')",
            )
            checks.check("runtime role select privilege", bool(select_privilege))
            checks.check(
                "runtime role cannot truncate",
                not bool(
                    _scalar(
                        restore,
                        "SELECT has_table_privilege('kapita_app', 'public.loans', 'TRUNCATE')",
                    )
                ),
            )
            checks.check(
                "runtime role cannot bypass rls",
                not bool(
                    _scalar(
                        restore,
                        "SELECT rolsuper OR rolbypassrls FROM pg_roles "
                        "WHERE rolname = 'kapita_app'",
                    )
                ),
            )
            with runtime_engine.connect() as runtime_connection:
                runtime_user = _scalar(runtime_connection, "SELECT current_user")
            checks.check("runtime connection uses restricted role", runtime_user == "kapita_app")

            lender_a = _scalar(
                restore, "SELECT id FROM lenders WHERE slug = 'drill-norte'"
            )
            lender_b = _scalar(
                restore, "SELECT id FROM lenders WHERE slug = 'drill-sur'"
            )
            owner_a = _scalar(
                restore,
                "SELECT id FROM user_accounts WHERE email = 'owner-norte@example.com'",
            )
            owner_b = _scalar(
                restore,
                "SELECT id FROM user_accounts WHERE email = 'owner-sur@example.com'",
            )
            admin_id = _scalar(
                restore,
                "SELECT id FROM user_accounts WHERE email = :email",
                email=ADMIN_EMAIL,
            )
            loan_a = _scalar(restore, "SELECT id FROM loans WHERE lender_id = :id", id=lender_a)
            loan_b = _scalar(restore, "SELECT id FROM loans WHERE lender_id = :id", id=lender_b)
            payment_b = _scalar(
                restore, "SELECT id FROM payments WHERE lender_id = :id", id=lender_b
            )
            borrower_a = _scalar(
                restore, "SELECT id FROM borrowers WHERE lender_id = :id", id=lender_a
            )
            borrower_b = _scalar(
                restore, "SELECT id FROM borrowers WHERE lender_id = :id", id=lender_b
            )

        assert isinstance(lender_a, UUID)
        assert isinstance(lender_b, UUID)
        assert isinstance(owner_a, UUID)
        assert isinstance(owner_b, UUID)
        assert isinstance(admin_id, UUID)
        assert isinstance(loan_a, UUID)
        assert isinstance(loan_b, UUID)
        assert isinstance(payment_b, UUID)
        assert isinstance(borrower_a, UUID)
        assert isinstance(borrower_b, UUID)

        context_a = RlsContext(
            mode="tenant", user_id=owner_a, lender_id=lender_a, role="LENDER_OWNER"
        )
        context_b = RlsContext(
            mode="tenant", user_id=owner_b, lender_id=lender_b, role="LENDER_OWNER"
        )
        platform = RlsContext(mode="platform", user_id=admin_id)

        checks.check(
            "rls no context hides borrowers",
            _rls_scalar(runtime_engine, None, "SELECT count(*) FROM borrowers") == 0,
        )
        checks.check(
            "rls tenant a borrowers",
            _rls_scalar(runtime_engine, context_a, "SELECT count(*) FROM borrowers") == 1,
        )
        checks.check(
            "rls tenant a loans",
            _rls_scalar(runtime_engine, context_a, "SELECT count(*) FROM loans") == 1,
        )
        checks.check(
            "rls tenant a payments",
            _rls_scalar(runtime_engine, context_a, "SELECT count(*) FROM payments") == 1,
        )
        checks.check(
            "rls tenant b borrowers",
            _rls_scalar(runtime_engine, context_b, "SELECT count(*) FROM borrowers") == 1,
        )
        checks.check(
            "rls tenant b loans",
            _rls_scalar(runtime_engine, context_b, "SELECT count(*) FROM loans") == 1,
        )
        checks.check(
            "rls tenant b payments",
            _rls_scalar(runtime_engine, context_b, "SELECT count(*) FROM payments") == 1,
        )
        checks.check(
            "rls tenant a cannot read tenant b",
            _rls_scalar(
                runtime_engine,
                context_a,
                "SELECT count(*) FROM loans WHERE lender_id = :id",
                id=lender_b,
            )
            == 0,
        )
        checks.check(
            "rls platform hides financial data",
            _rls_scalar(runtime_engine, platform, "SELECT count(*) FROM loans") == 0
            and _rls_scalar(runtime_engine, platform, "SELECT count(*) FROM borrowers") == 0,
        )

        app = create_app()

        def override_get_db() -> Any:
            with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app) as client:
            owner_a_token = _login(
                client, "owner-norte@example.com", OWNER_PASSWORD, "drill-norte"
            )
            owner_b_token = _login(client, "owner-sur@example.com", OWNER_PASSWORD, "drill-sur")
            admin_token = _login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
            borrower_token = _login(
                client, "portal-drill@example.com", PORTAL_PASSWORD, "drill-norte"
            )

            borrowers = client.get("/api/v1/borrowers", headers=_auth(owner_a_token))
            checks.check("api tenant a borrowers", borrowers.status_code == 200)
            checks.check(
                "api tenant a borrower scope",
                [item["id"] for item in borrowers.json()] == [str(borrower_a)],
            )
            checks.check(
                "api tenant a own loan",
                client.get(f"/api/v1/loans/{loan_a}", headers=_auth(owner_a_token)).status_code
                == 200,
            )
            checks.check(
                "api tenant a foreign loan",
                client.get(f"/api/v1/loans/{loan_b}", headers=_auth(owner_a_token)).status_code
                == 404,
            )
            checks.check(
                "api tenant b foreign loan",
                client.get(f"/api/v1/loans/{loan_a}", headers=_auth(owner_b_token)).status_code
                == 404,
            )
            checks.check(
                "api tenant a foreign payment",
                client.get(
                    f"/api/v1/payments/{payment_b}", headers=_auth(owner_a_token)
                ).status_code
                == 404,
            )
            checks.check(
                "api tenant a foreign borrower",
                client.get(
                    f"/api/v1/borrowers/{borrower_b}", headers=_auth(owner_a_token)
                ).status_code
                == 404,
            )
            dashboard = client.get(
                "/api/v1/reports/operations-dashboard", headers=_auth(owner_a_token)
            )
            checks.check("api dashboard", dashboard.status_code == 200)
            checks.check(
                "api dashboard cash",
                dashboard.status_code == 200
                and dashboard.json()["cash_received_period"] == "100.00",
            )
            me = client.get("/api/v1/borrowers/me", headers=_auth(borrower_token))
            checks.check("api borrower portal", me.status_code == 200)
            checks.check(
                "api borrower own record",
                me.status_code == 200 and me.json()["id"] == str(borrower_a),
            )
            checks.check(
                "api borrower foreign loan",
                client.get(
                    f"/api/v1/loans/{loan_b}", headers=_auth(borrower_token)
                ).status_code
                == 404,
            )
            checks.check(
                "api platform summary",
                client.get("/api/v1/platform/summary", headers=_auth(admin_token)).status_code
                == 200,
            )
            checks.check(
                "api platform cannot read borrowers",
                client.get("/api/v1/borrowers", headers=_auth(admin_token)).status_code == 403,
            )

        report = {
            "status": "ok" if not checks.failures else "failed",
            "alembic_revision": str(source_revision),
            "tables_compared": len(TABLES),
            "checks_passed": checks.passed,
            "failures": checks.failures,
            "source_database": source_engine.url.database,
            "restore_database": restore_engine.url.database,
        }
        print(json.dumps(report, indent=2, default=str))
        if checks.failures:
            raise SystemExit(1)
    finally:
        source_engine.dispose()
        restore_engine.dispose()
        runtime_engine.dispose()


if __name__ == "__main__":
    main()
