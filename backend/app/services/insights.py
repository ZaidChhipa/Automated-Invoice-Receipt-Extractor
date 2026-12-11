from decimal import Decimal
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice
from app.schemas import InvoiceInsights, InvoiceWarning
from app.services.validator import TOLERANCE, duplicate_invoices


def invoice_insights(db: Session, invoice: Invoice, owner_id: str) -> InvoiceInsights:
    warnings: list[InvoiceWarning] = []
    if invoice.vendor_name and invoice.invoice_number and invoice.total_amount is not None:
        duplicates = duplicate_invoices(
            db, invoice.vendor_name, invoice.invoice_number, invoice.total_amount, owner_id, invoice.id
        )
        if duplicates:
            details = ", ".join(
                f"{item.file_name} ({item.invoice_date or 'date unknown'}, {item.currency} {item.total_amount})"
                for item in duplicates
            )
            warnings.append(InvoiceWarning(
                kind="duplicate",
                message=f"Possible duplicate: same vendor, invoice number and total as {details}.",
                related_invoice_ids=[item.id for item in duplicates],
            ))
    if all(value is not None for value in (invoice.subtotal, invoice.tax_amount, invoice.total_amount)):
        expected = invoice.subtotal + invoice.tax_amount - (invoice.discount_amount or Decimal(0))
        if abs(expected - invoice.total_amount) > TOLERANCE:
            warnings.append(InvoiceWarning(
                kind="arithmetic",
                message=f"Subtotal plus tax minus discount is {invoice.currency} {expected:.2f}; "
                        f"the recorded total is {invoice.currency} {invoice.total_amount:.2f} "
                        f"(tolerance {TOLERANCE}).",
            ))
    if invoice.vendor_name and invoice.total_amount is not None and invoice.invoice_date:
        history = list(db.scalars(
            select(Invoice).where(
                Invoice.owner_id == owner_id,
                Invoice.id != invoice.id,
                func.lower(func.trim(Invoice.vendor_name)) == invoice.vendor_name.strip().lower(),
                func.upper(func.trim(Invoice.currency)) == invoice.currency.strip().upper(),
                Invoice.invoice_date < invoice.invoice_date,
                Invoice.total_amount.is_not(None),
                Invoice.status.in_(("verified", "needs_review")),
            ).order_by(Invoice.invoice_date.desc()).limit(100)
        ))
        if len(history) >= 3:
            typical = median(item.total_amount for item in history)
            is_unusual = (
                typical > 0
                and abs(invoice.total_amount - typical) > TOLERANCE
                and (invoice.total_amount > typical * 2 or invoice.total_amount < typical / 2)
            ) or (typical == 0 and abs(invoice.total_amount) > TOLERANCE)
            if is_unusual:
                warnings.append(InvoiceWarning(
                    kind="unusual_total",
                    message=f"Total {invoice.currency} {invoice.total_amount:.2f} is outside the "
                            f"half-to-double range around the median {invoice.currency} {typical:.2f} of "
                            f"{len(history)} earlier invoices for this vendor.",
                    related_invoice_ids=[item.id for item in history],
                ))
    return InvoiceInsights(warnings=warnings)
