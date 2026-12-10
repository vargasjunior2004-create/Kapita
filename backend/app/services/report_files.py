"""Render the same captured rows as Excel or PDF."""

from datetime import datetime
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import Cell
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.schemas.reports import ExportReportPage
from app.services.report_exports import LOCAL

MONEY_COLUMNS: dict[str, set[int]] = {
    "portfolio": {3, 4, 5},
    "loans": {3, 4, 5},
    "installments": {4, 5, 6, 7},
    "cash": {5, 6, 9},
    "overdue": {4, 5, 6, 8},
    "condonations": {3},
    "borrowers": set(),
}
TOTAL_LABELS = {
    "portfolio": "Saldo pendiente",
    "loans": "Capital contratado",
    "installments": "Saldo pendiente",
    "cash": "Recaudación neta",
    "overdue": "Saldo vencido",
    "condonations": "Importe condonado",
}


def _metadata(report: ExportReportPage) -> list[str]:
    filters = report.filters
    uses_period = report.report_type in ("loans", "installments", "cash", "condonations")
    uses_cutoff = report.report_type in ("portfolio", "overdue")
    result = [
        f"Generado: {datetime.now(LOCAL):%Y-%m-%d %H:%M:%S} America/La_Paz",
        f"Captura: {report.captured_at.astimezone(LOCAL):%Y-%m-%d %H:%M:%S} America/La_Paz",
        (
            f"Período: {filters.start_date} a {filters.end_date}"
            if uses_period
            else "Período: no aplica"
        ),
        (f"Corte: {filters.as_of}" if uses_cutoff else "Corte: no aplica"),
        f"Estado: {filters.status or 'Todos'} · Préstamo: {filters.loan_id or 'Todos'}",
        f"Registros: {report.total_count}",
    ]
    if report.total_amount is not None:
        result.append(f"{TOTAL_LABELS[report.report_type]}: BOB {report.total_amount}")
    if report.report_type in ("portfolio", "overdue", "installments"):
        result.append("Los saldos son actuales; el corte no reconstruye saldos históricos.")
    return result


def excel_file(report: ExportReportPage, rows: list[list[str]]) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Reporte")

    def text_cell(value: str) -> Cell:
        cell = WriteOnlyCell(sheet, value=value)
        cell.data_type = "s"
        return cell

    sheet.append([text_cell(f"Kapita · {report.title}")])
    for line in _metadata(report):
        sheet.append([text_cell(line)])
    sheet.append([])
    headers = [text_cell(column) for column in report.columns]
    for cell in headers:
        cell.font = Font(bold=True)
    sheet.append(headers)
    for row in rows:
        cells = []
        for index, value in enumerate(row):
            if index in MONEY_COLUMNS[report.report_type] and value:
                cell = WriteOnlyCell(sheet, value=Decimal(value))  # type: ignore[arg-type]
                cell.number_format = "#,##0.00"
            else:
                cell = text_cell(value)
            cells.append(cell)
        sheet.append(cells)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def pdf_file(report: ExportReportPage, rows: list[list[str]]) -> bytes:
    output = BytesIO()
    size = landscape(A3)
    document = SimpleDocTemplate(
        output,
        pagesize=size,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )
    heading = ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=15, leading=19)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=8, leading=11)
    cell_style = ParagraphStyle(
        "cell", fontName="Helvetica", fontSize=6, leading=8, alignment=TA_LEFT, wordWrap="CJK"
    )
    header_style = ParagraphStyle("header", parent=cell_style, fontName="Helvetica-Bold")
    story: list[Flowable] = [Paragraph(escape(f"Kapita · {report.title}"), heading)]
    story.extend(Paragraph(escape(line), body) for line in _metadata(report))
    story.append(Spacer(1, 5 * mm))
    data = [[Paragraph(escape(column), header_style) for column in report.columns]]
    for row in rows:
        data.append([Paragraph(escape(value).replace("\n", "<br/>"), cell_style) for value in row])
    table = LongTable(
        data,
        colWidths=[(size[0] - 24 * mm) / len(report.columns)] * len(report.columns),
        repeatRows=1,
        splitInRow=1,
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4f2ef")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d9e1de")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(table)
    document.build(story)
    return output.getvalue()
