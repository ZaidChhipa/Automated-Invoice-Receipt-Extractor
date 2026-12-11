from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice
from app.schemas import InvoiceExtraction


TOLERANCE = Decimal("0.05")


def duplicate_invoices(
    db: Session,
    vendor: str,
    number: str,
    total: Decimal,
    owner_id: str | None,
    exclude_id: str | None = None,
) -> list[Invoice]:
    query = select(Invoice).where(
        func.lower(Invoice.vendor_name) == vendor.strip().lower(),
        func.lower(Invoice.invoice_number) == number.strip().lower(),
        Invoice.total_amount == total,
    )
    if owner_id is not None:
        query = query.where(Invoice.owner_id == owner_id)
    if exclude_id:
        query = query.where(Invoice.id != exclude_id)
    return list(db.scalars(query.limit(10)))


def validate_extraction(
    data: InvoiceExtraction,
    db: Session,
    exclude_id: str | None = None,
    owner_id: str | None = None,
) -> list[str]:
    notes: list[str] = []
    if not data.vendor_name or not data.vendor_name.strip():
        notes.append("Vendor name is missing.")
    if data.invoice_date is None:
        notes.append("Invoice date is missing.")
    if data.total_amount is None or Decimal(str(data.total_amount)) == 0:
        notes.append("Total amount is missing or zero.")

    if data.subtotal is not None and data.tax_amount is not None and data.total_amount is not None:
        discount = Decimal(str(data.discount_amount or 0))
        expected = Decimal(str(data.subtotal)) + Decimal(str(data.tax_amount)) - discount
        if abs(expected - Decimal(str(data.total_amount))) > TOLERANCE:
            notes.append("Subtotal + tax - discount does not match the total (tolerance: 0.05).")

    if data.line_items and data.subtotal is not None:
        line_sum = sum((Decimal(str(item.line_total or 0)) for item in data.line_items), Decimal(0))
        if abs(line_sum - Decimal(str(data.subtotal))) > TOLERANCE:
            notes.append("Line item totals do not match the subtotal (tolerance: 0.05).")

    if data.vendor_name and data.invoice_number and data.total_amount is not None:
        if duplicate_invoices(
            db, data.vendor_name, data.invoice_number, Decimal(str(data.total_amount)), owner_id, exclude_id
        ):
            notes.append("A possible duplicate exists with the same vendor, invoice number, and total.")
    return notes
