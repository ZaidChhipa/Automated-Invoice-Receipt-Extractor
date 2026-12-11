from io import BytesIO, StringIO

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select

from app.models import Invoice


SUMMARY_COLUMNS = [
    "Invoice ID", "Date", "Vendor", "Invoice #", "Category", "Currency",
    "Subtotal", "Tax", "Total", "Status",
]


def _invoice_rows(invoices: list[Invoice]) -> tuple[list[dict], list[dict]]:
    summary, items = [], []
    for invoice in invoices:
        summary.append({
            "Invoice ID": invoice.id,
            "Date": invoice.invoice_date.isoformat() if invoice.invoice_date else "",
            "Vendor": invoice.vendor_name or "",
            "Invoice #": invoice.invoice_number or "",
            "Category": invoice.category or "",
            "Currency": invoice.currency,
            "Subtotal": float(invoice.subtotal) if invoice.subtotal is not None else None,
            "Tax": float(invoice.tax_amount) if invoice.tax_amount is not None else None,
            "Total": float(invoice.total_amount) if invoice.total_amount is not None else None,
            "Status": invoice.status.replace("_", " ").title(),
        })
        for item in invoice.line_items:
            items.append({
                "Invoice ID": invoice.id,
                "Vendor": invoice.vendor_name or "",
                "Description": item.description,
                "Quantity": float(item.quantity),
                "Unit Price": float(item.unit_price) if item.unit_price is not None else None,
                "Line Total": float(item.total_price) if item.total_price is not None else None,
            })
    return summary, items


def _load_invoices(db: Session, owner_id: str, invoice_ids: list[str] | None) -> list[Invoice]:
    query = select(Invoice).options(selectinload(Invoice.line_items)).order_by(Invoice.created_at.desc())
    query = query.where(Invoice.owner_id == owner_id)
    if invoice_ids is not None:
        if not invoice_ids:
            return []
        query = query.where(Invoice.id.in_(invoice_ids))
    return list(db.scalars(query).unique())


def export_xlsx(db: Session, owner_id: str, invoice_ids: list[str] | None = None) -> BytesIO:
    invoices = _load_invoices(db, owner_id, invoice_ids)
    summary_rows, item_rows = _invoice_rows(invoices)
    summary = pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS)
    items = pd.DataFrame(
        item_rows,
        columns=["Invoice ID", "Vendor", "Description", "Quantity", "Unit Price", "Line Total"],
    )
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="Invoices_Summary", index=False)
        items.to_excel(writer, sheet_name="Line_Items_Detail", index=False)
        workbook = writer.book
        header_fill = PatternFill("solid", fgColor="E8F0FE")
        thin_gray = Side(style="thin", color="D9E1EA")
        for worksheet in workbook.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            for cell in worksheet[1]:
                cell.font = Font(bold=True, color="183153")
                cell.fill = header_fill
                cell.alignment = Alignment(vertical="center")
                cell.border = Border(bottom=thin_gray)
            for column_cells in worksheet.columns:
                letter = get_column_letter(column_cells[0].column)
                width = max((len(str(cell.value or "")) for cell in column_cells), default=10)
                worksheet.column_dimensions[letter].width = min(max(width + 2, 12), 42)
            for row in worksheet.iter_rows(min_row=2):
                for cell in row:
                    cell.border = Border(bottom=thin_gray)
            if worksheet.title == "Invoices_Summary":
                for row in worksheet.iter_rows(min_row=2, min_col=7, max_col=9):
                    for cell in row:
                        cell.number_format = '#,##0.00'
                if len(summary_rows):
                    total_row = len(summary_rows) + 2
                    worksheet.cell(total_row, 6, "Totals")
                    for column in (7, 8, 9):
                        letter = get_column_letter(column)
                        cell = worksheet.cell(total_row, column, f"=SUM({letter}2:{letter}{total_row - 1})")
                        cell.number_format = '#,##0.00'
                        cell.font = Font(bold=True)
                        cell.border = Border(top=thin_gray)
                    worksheet.cell(total_row, 6).font = Font(bold=True)
                    worksheet.cell(total_row, 6).border = Border(top=thin_gray)
            else:
                for row in worksheet.iter_rows(min_row=2, min_col=5, max_col=6):
                    for cell in row:
                        cell.number_format = '#,##0.00'
    output.seek(0)
    return output


def export_csv(db: Session, owner_id: str, invoice_ids: list[str] | None = None) -> StringIO:
    invoices = _load_invoices(db, owner_id, invoice_ids)
    summary_rows, _ = _invoice_rows(invoices)
    output = StringIO()
    pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS).to_csv(output, index=False)
    output.seek(0)
    return output
