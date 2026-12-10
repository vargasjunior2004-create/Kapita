"""Operational reports endpoints."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.api.deps import DbSession, LenderOwner
from app.schemas.reports import (
    ExportReportPage,
    ExportReportRequest,
    OperationsDashboard,
    ReportDetailPage,
    ReportDetailRequest,
)
from app.services import report_details, report_exports, report_files
from app.services import reports as report_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/snapshots", response_model=ExportReportPage)
def post_report_snapshot(
    payload: ExportReportRequest,
    current_user: LenderOwner,
    db: DbSession,
) -> ExportReportPage:
    return report_exports.create_report(db, current_user, payload)


@router.get("/snapshots/{snapshot_id}", response_model=ExportReportPage)
def get_report_snapshot(
    snapshot_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
    page: int = Query(default=1, ge=1),
) -> ExportReportPage:
    return report_exports.report_page(db, current_user, snapshot_id, page)


@router.get("/snapshots/{snapshot_id}/export")
def export_report_snapshot(
    snapshot_id: UUID,
    format: Literal["xlsx", "pdf"],
    current_user: LenderOwner,
    db: DbSession,
) -> Response:
    report, rows = report_exports.export_rows(db, current_user, snapshot_id)
    content = (
        report_files.excel_file(report, rows)
        if format == "xlsx"
        else report_files.pdf_file(report, rows)
    )
    media_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if format == "xlsx"
        else "application/pdf"
    )
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="kapita-{report.report_type}.{format}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/operations-dashboard", response_model=OperationsDashboard)
def get_operations_dashboard(
    current_user: LenderOwner,
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    as_of: date | None = None,
) -> OperationsDashboard:
    """Return scoped operational and financial metrics for the selected period."""
    return report_service.operations_dashboard(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        as_of=as_of,
    )


@router.post("/operations-dashboard/snapshots", response_model=ReportDetailPage)
def post_dashboard_snapshot(
    payload: ReportDetailRequest,
    current_user: LenderOwner,
    db: DbSession,
) -> ReportDetailPage:
    """Capture a metric and return its first page."""
    return report_details.create_snapshot(db, current_user, payload)


@router.get("/operations-dashboard/snapshots/{snapshot_id}", response_model=ReportDetailPage)
def get_dashboard_snapshot(
    snapshot_id: UUID,
    current_user: LenderOwner,
    db: DbSession,
    page: int = Query(default=1, ge=1),
) -> ReportDetailPage:
    """Read one page of a previously captured metric."""
    return report_details.get_snapshot_page(db, current_user, snapshot_id, page)
