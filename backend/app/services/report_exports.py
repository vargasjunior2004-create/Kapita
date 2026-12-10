"""Scoped, immutable report captures shared by preview and exports."""

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, delete, func, insert, or_, select
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser
from app.db.models.borrower import Borrower
from app.db.models.enums import BorrowerStatus, InstallmentStatus, LoanStatus
from app.db.models.loan import Installment, Loan
from app.db.models.report_snapshot import ReportSnapshot, ReportSnapshotItem
from app.db.session import derived_session
from app.schemas.reports import (
    CashDetailItem,
    CondonationDetailItem,
    ExportReportPage,
    ExportReportRequest,
    InstallmentDetailItem,
    LoanDetailItem,
    ReportDetailRequest,
)
from app.services.borrowers import _visible_borrowers
from app.services.report_details import _cash_items, _condonation_items, _portfolio_items
from app.services.reports import (
    _period_dates,
    _utc_period_bounds,
    effective_installment_ids,
    visible_loan_ids,
)

PAGE_SIZE = 25
MAX_ROWS = 5000
BATCH_SIZE = 100
ZERO = Decimal("0.00")
LOCAL = ZoneInfo("America/La_Paz")

DEFINITIONS: dict[str, tuple[str, list[str], bool]] = {
    "portfolio": (
        "Cartera",
        [
            "Prestatario",
            "Préstamo",
            "Desembolso",
            "Capital pendiente",
            "Interés pendiente",
            "Saldo pendiente",
            "Estado",
        ],
        True,
    ),
    "loans": (
        "Préstamos",
        [
            "Prestatario",
            "Préstamo",
            "Formalización",
            "Capital",
            "Interés",
            "Total contratado",
            "Cuotas",
            "Frecuencia",
            "Estado",
        ],
        True,
    ),
    "installments": (
        "Cuotas",
        [
            "Prestatario",
            "Préstamo",
            "Cuota",
            "Vencimiento",
            "Programado",
            "Abonado",
            "Condonado",
            "Saldo pendiente",
            "Estado",
        ],
        True,
    ),
    "cash": (
        "Recaudación",
        [
            "Tipo",
            "Prestatario",
            "Préstamo",
            "Pago",
            "Fecha del movimiento",
            "Recibido",
            "Contribución neta",
            "Registrado por",
            "Cuotas",
            "Sin aplicar",
            "Motivo",
        ],
        True,
    ),
    "overdue": (
        "Morosidad",
        [
            "Prestatario",
            "Préstamo",
            "Cuota",
            "Vencimiento",
            "Programado",
            "Abonado",
            "Saldo pendiente",
            "Días de atraso",
            "Total por prestatario",
        ],
        True,
    ),
    "borrowers": (
        "Prestatarios",
        ["Prestatario", "Documento", "Teléfono", "Correo", "Estado"],
        False,
    ),
    "condonations": (
        "Condonaciones",
        ["Prestatario", "Préstamo", "Cuota", "Importe", "Fecha", "Usuario", "Motivo"],
        True,
    ),
}


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(LOCAL).strftime("%Y-%m-%d %H:%M")
    return re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f]",
        lambda match: f"\\u{ord(match.group()):04x}",
        str(value),
    )


def _validate(request: ExportReportRequest) -> None:
    _period_dates(request.start_date, request.end_date, request.as_of)
    if request.end_date == date.max and request.report_type in ("loans", "cash", "condonations"):
        raise HTTPException(422, "La fecha final está fuera del rango permitido.")
    if request.report_type == "borrowers" and request.loan_id:
        raise HTTPException(422, "El informe de prestatarios no admite filtro de préstamo.")
    valid_statuses: dict[str, set[str]] = {
        "portfolio": {LoanStatus.ACTIVO.value, LoanStatus.ATRASADO.value},
        "overdue": {LoanStatus.ACTIVO.value, LoanStatus.ATRASADO.value},
        "loans": {item.value for item in LoanStatus},
        "installments": {item.value for item in InstallmentStatus},
        "borrowers": {item.value for item in BorrowerStatus},
    }
    if request.status and request.status not in valid_statuses.get(request.report_type, set()):
        raise HTTPException(422, "Estado inválido para este informe.")


def _rows(
    db: Session, actor: CurrentUser, request: ExportReportRequest
) -> Iterator[tuple[UUID | None, UUID | None, Decimal, list[str]]]:
    visible = visible_loan_ids(actor)
    kind = request.report_type
    if kind in ("portfolio", "overdue", "cash", "condonations"):
        metric = {
            "portfolio": "active",
            "overdue": "overdue",
            "cash": "cash",
            "condonations": "condoned",
        }[kind]
        detail = ReportDetailRequest.model_validate(
            {
                "metric": metric,
                "start_date": request.start_date,
                "end_date": request.end_date,
                "as_of": request.as_of,
            }
        )
        if kind in ("portfolio", "overdue"):
            source = _portfolio_items(
                db,
                actor,
                detail,
                loan_id=request.loan_id,
                loan_status=LoanStatus(request.status) if request.status else None,
            )
        elif kind == "cash":
            source = _cash_items(db, actor, detail, loan_id=request.loan_id)
        else:
            source = _condonation_items(db, actor, detail, loan_id=request.loan_id)
        for loan_id, contribution, item in source:
            if isinstance(item, LoanDetailItem):
                values = [
                    item.borrower_name,
                    item.loan_id,
                    item.disbursement_date,
                    item.principal_balance,
                    item.interest_balance,
                    item.total_balance,
                    item.loan_status,
                ]
            elif isinstance(item, InstallmentDetailItem):
                values = [
                    item.borrower_name,
                    item.loan_id,
                    item.installment_number,
                    item.due_date,
                    item.scheduled_amount,
                    item.paid_amount,
                    item.balance,
                    item.days_overdue,
                    item.borrower_overdue_total,
                ]
            elif isinstance(item, CashDetailItem):
                allocations = "; ".join(
                    f"{allocation.installment_number}: {allocation.amount}"
                    for allocation in item.allocations
                )
                values = [
                    "Pago" if item.kind == "payment" else "Reversión",
                    item.borrower_name,
                    item.loan_id,
                    item.payment_id,
                    item.event_at,
                    item.amount_received,
                    item.contribution,
                    item.registered_by,
                    allocations,
                    item.unapplied_amount,
                    item.reversal_reason,
                ]
            elif isinstance(item, CondonationDetailItem):
                values = [
                    item.borrower_name,
                    item.loan_id,
                    item.installment_number,
                    item.amount,
                    item.applied_at,
                    item.applied_by,
                    item.reason,
                ]
            else:
                raise RuntimeError("Tipo de detalle de reporte desconocido")
            yield loan_id, None, contribution, [_text(value) for value in values]
        return

    if kind == "borrowers":
        borrower_statement = _visible_borrowers(actor)
        if request.status:
            borrower_statement = borrower_statement.where(
                Borrower.status == BorrowerStatus(request.status)
            )
        for borrower in db.scalars(
            borrower_statement.order_by(Borrower.full_name, Borrower.id).limit(MAX_ROWS + 1)
        ):
            yield (
                None,
                borrower.id,
                ZERO,
                [
                    _text(value)
                    for value in (
                        borrower.full_name,
                        borrower.document_number,
                        borrower.phone,
                        borrower.email,
                        borrower.status.value,
                    )
                ],
            )
        return

    loans = select(Loan.id).where(Loan.id.in_(visible))
    if request.loan_id:
        loans = loans.where(Loan.id == request.loan_id)
    if kind == "loans":
        start, end = _utc_period_bounds(request.start_date, request.end_date)
        loan_statement = (
            select(Loan, Borrower.full_name)
            .join(Borrower, Borrower.id == Loan.borrower_id)
            .where(Loan.id.in_(loans), Loan.formalized_at >= start, Loan.formalized_at < end)
        )
        if request.status:
            loan_statement = loan_statement.where(Loan.status == LoanStatus(request.status))
        loan_rows = db.execute(
            loan_statement.order_by(Borrower.full_name, Loan.id)
            .limit(MAX_ROWS + 1)
            .execution_options(yield_per=BATCH_SIZE)
        )
        for loan, name in loan_rows:
            values = [
                name,
                loan.id,
                loan.formalized_at,
                loan.principal_amount,
                loan.interest_total,
                loan.total_payable,
                loan.term_count,
                loan.frequency_type.value,
                loan.status.value,
            ]
            yield loan.id, None, loan.principal_amount, [_text(value) for value in values]
        return

    due = func.coalesce(Installment.adjusted_due_date, Installment.scheduled_due_date)
    installment_statement = (
        select(Installment, Borrower.full_name, due)
        .join(Loan, Loan.id == Installment.loan_id)
        .join(Borrower, Borrower.id == Loan.borrower_id)
        .where(
            Installment.id.in_(effective_installment_ids(loans)),
            due >= request.start_date,
            due <= request.end_date,
        )
    )
    if request.status:
        installment_statement = installment_statement.where(
            Installment.status == InstallmentStatus(request.status)
        )
    installment_rows = db.execute(
        installment_statement.order_by(
            Borrower.full_name, Loan.id, due, Installment.installment_number
        )
        .limit(MAX_ROWS + 1)
        .execution_options(yield_per=BATCH_SIZE)
    )
    for installment, name, due_date in installment_rows:
        values = [
            name,
            installment.loan_id,
            installment.installment_number,
            due_date,
            installment.total_scheduled,
            installment.principal_paid + installment.interest_paid,
            installment.principal_condoned + installment.interest_condoned,
            installment.total_balance,
            installment.status.value,
        ]
        yield (
            installment.loan_id,
            None,
            installment.total_balance,
            [_text(value) for value in values],
        )


def create_report(
    db: Session, actor: CurrentUser, request: ExportReportRequest
) -> ExportReportPage:
    visible_loan_ids(actor)
    _validate(request)
    assert actor.lender_id is not None
    now = datetime.now(UTC)
    with derived_session(db) as capture:
        capture.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        capture.execute(delete(ReportSnapshot).where(ReportSnapshot.expires_at <= now))
        snapshot = ReportSnapshot(
            lender_id=actor.lender_id,
            user_id=actor.user_id,
            metric=f"export_{request.report_type}",
            as_of=request.as_of,
            period_start=request.start_date,
            period_end=request.end_date,
            created_at=now,
            expires_at=now + timedelta(minutes=10),
            filters=request.model_dump(mode="json"),
        )
        capture.add(snapshot)
        capture.flush()
        batch: list[dict[str, Any]] = []
        for position, (loan_id, borrower_id, contribution, values) in enumerate(
            _rows(capture, actor, request), start=1
        ):
            if position > MAX_ROWS:
                raise HTTPException(
                    413, f"El informe supera {MAX_ROWS} registros. Reduce los filtros."
                )
            batch.append(
                {
                    "snapshot_id": snapshot.id,
                    "position": position,
                    "loan_id": loan_id,
                    "borrower_id": borrower_id,
                    "contribution": contribution,
                    "payload": {"values": values},
                }
            )
            if len(batch) == BATCH_SIZE:
                capture.execute(insert(ReportSnapshotItem), batch)
                batch.clear()
        if batch:
            capture.execute(insert(ReportSnapshotItem), batch)
        snapshot_id = snapshot.id
        capture.commit()
    return report_page(db, actor, snapshot_id, 1)


def _authorized_snapshot(db: Session, actor: CurrentUser, snapshot_id: UUID) -> ReportSnapshot:
    visible = visible_loan_ids(actor)
    snapshot = db.scalar(
        select(ReportSnapshot).where(
            ReportSnapshot.id == snapshot_id,
            ReportSnapshot.user_id == actor.user_id,
            ReportSnapshot.lender_id == actor.lender_id,
            ReportSnapshot.metric.like("export\\_%", escape="\\"),
        )
    )
    if snapshot is None or snapshot.filters is None:
        raise HTTPException(404, "Informe no encontrado.")
    if snapshot.expires_at <= datetime.now(UTC):
        raise HTTPException(410, "El informe venció. Genera una nueva vista previa.")
    borrowers = _visible_borrowers(actor).with_only_columns(Borrower.id)
    inaccessible = db.scalar(
        select(ReportSnapshotItem.position)
        .where(
            ReportSnapshotItem.snapshot_id == snapshot.id,
            or_(
                and_(
                    ReportSnapshotItem.loan_id.is_not(None),
                    ReportSnapshotItem.loan_id.not_in(visible),
                ),
                and_(
                    ReportSnapshotItem.borrower_id.is_not(None),
                    ReportSnapshotItem.borrower_id.not_in(borrowers),
                ),
            ),
        )
        .limit(1)
    )
    if inaccessible is not None:
        raise HTTPException(409, "Tu alcance cambió. Genera una nueva vista previa.")
    return snapshot


def report_page(db: Session, actor: CurrentUser, snapshot_id: UUID, page: int) -> ExportReportPage:
    snapshot = _authorized_snapshot(db, actor, snapshot_id)
    request = ExportReportRequest.model_validate(snapshot.filters)
    title, columns, has_total = DEFINITIONS[request.report_type]
    total, count = db.execute(
        select(func.coalesce(func.sum(ReportSnapshotItem.contribution), ZERO), func.count()).where(
            ReportSnapshotItem.snapshot_id == snapshot.id
        )
    ).one()
    payloads: list[dict[str, Any]] = list(
        db.scalars(
            select(ReportSnapshotItem.payload)
            .where(ReportSnapshotItem.snapshot_id == snapshot.id)
            .order_by(ReportSnapshotItem.position)
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        ).all()
    )
    return ExportReportPage(
        snapshot_id=snapshot.id,
        report_type=request.report_type,
        title=title,
        filters=request,
        captured_at=snapshot.created_at,
        expires_at=snapshot.expires_at,
        total_amount=total if has_total else None,
        total_count=count,
        columns=columns,
        items=[payload["values"] for payload in payloads],
        page=page,
        page_size=PAGE_SIZE,
    )


def export_rows(
    db: Session, actor: CurrentUser, snapshot_id: UUID
) -> tuple[ExportReportPage, list[list[str]]]:
    page = report_page(db, actor, snapshot_id, 1)
    payloads: list[dict[str, Any]] = list(
        db.scalars(
            select(ReportSnapshotItem.payload)
            .where(ReportSnapshotItem.snapshot_id == snapshot_id)
            .order_by(ReportSnapshotItem.position)
        ).all()
    )
    return page, [payload["values"] for payload in payloads]
