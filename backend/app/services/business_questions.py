from collections import defaultdict
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Invoice
from app.schemas import BusinessReference, ReceiptAnswer, ReceiptQueryPlan


def product_key(value: str) -> str:
    return " ".join(value.split()).casefold()


def execute_business_plan(db: Session, owner_id: str, plan: ReceiptQueryPlan) -> ReceiptAnswer:
    if not plan.business_type:
        return ReceiptAnswer(answer="Are you asking about sales or purchases?")
    if not plan.metric:
        return ReceiptAnswer(answer="Should I compare money or quantity of units?")
    if plan.group_by not in {"none", "product", "month", "vendor"}:
        return ReceiptAnswer(answer="Please choose product, vendor, month, or overall grouping.")
    if plan.metric == "vendors" and (plan.business_type != "purchase" or not plan.product or plan.group_by != "vendor"):
        return ReceiptAnswer(answer="Please specify the product whose purchase vendors you want to see.")
    if plan.compare_start_date and plan.group_by == "month":
        return ReceiptAnswer(answer="Monthly comparisons across two periods are not supported. Ask for each period separately.")

    filters = [Invoice.owner_id == owner_id, Invoice.status.in_(("verified", "needs_review"))]
    if plan.currency:
        filters.append(func.upper(Invoice.currency) == plan.currency)
    if plan.vendor:
        filters.append(Invoice.vendor_name.icontains(plan.vendor, autoescape=True))
    if plan.category:
        filters.append(Invoice.category.ilike(plan.category))
    if plan.start_date or plan.end_date:
        first = []
        if plan.start_date:
            first.append(Invoice.invoice_date >= plan.start_date)
        if plan.end_date:
            first.append(Invoice.invoice_date <= plan.end_date)
        ranges = [and_(*first)]
        if plan.compare_start_date and plan.compare_end_date:
            ranges.append(and_(Invoice.invoice_date >= plan.compare_start_date, Invoice.invoice_date <= plan.compare_end_date))
        filters.append(or_(Invoice.invoice_date.is_(None), *ranges))

    invoices = list(db.scalars(
        select(Invoice).options(selectinload(Invoice.line_items)).where(*filters)
        .order_by(Invoice.invoice_date.desc(), Invoice.id)
    ).unique())
    excluded_processing = db.scalar(
        select(func.count()).select_from(Invoice).where(
            Invoice.owner_id == owner_id, Invoice.status.in_(("pending", "processing", "failed"))
        )
    ) or 0
    base_type = plan.business_type
    return_type = f"{base_type}_return"
    # Each dimension is a currency for amounts, a unit for quantities, or a vendor count.
    values: dict[tuple[str, str], list[Decimal]] = defaultdict(lambda: [Decimal(0), Decimal(0)])
    seen: dict[tuple[str, str], list[bool]] = defaultdict(lambda: [False, False])
    display_names: dict[tuple[str, str], str] = {}
    vendor_invoices: dict[tuple[str, str, int], set[str]] = defaultdict(set)
    refs: list[tuple[tuple[str, str], BusinessReference]] = []
    unknown_ids: set[str] = set()
    undated_ids: set[str] = set()
    empty_ids: set[str] = set()
    missing_value = 0
    missing_product = 0
    unconfirmed_quantity = 0

    for invoice in invoices:
        if invoice.invoice_date is None and (plan.start_date or plan.end_date):
            undated_ids.add(invoice.id)
            continue
        comparison = bool(
            plan.compare_start_date and plan.compare_end_date and invoice.invoice_date
            and plan.compare_start_date <= invoice.invoice_date <= plan.compare_end_date
        )
        period = 1 if comparison else 0
        if invoice.document_type == "unknown":
            unknown_ids.add(invoice.id)
            continue
        if invoice.document_type not in (base_type, return_type):
            continue
        if plan.metric == "vendors" and invoice.document_type == return_type:
            continue
        if not invoice.line_items:
            empty_ids.add(invoice.id)
        for item in invoice.line_items:
            name = " ".join((item.product_name or item.description).split())
            if not name:
                missing_product += 1
                continue
            if plan.product and product_key(plan.product) not in {product_key(name), product_key(item.description)}:
                continue
            if plan.metric == "amount":
                if item.total_price is None:
                    missing_value += 1
                    continue
                dimension = invoice.currency.upper()
                amount = item.total_price
            elif plan.metric == "quantity":
                if not item.quantity_confirmed or not item.unit or not item.unit.strip():
                    unconfirmed_quantity += 1
                    continue
                dimension = product_key(item.unit)
                amount = item.quantity
            else:
                dimension = "invoices"
                amount = Decimal(0)
            if invoice.document_type == return_type:
                amount = -abs(amount)
            if plan.group_by == "product":
                label = name
            elif plan.group_by == "vendor":
                label = invoice.vendor_name or "Unknown vendor"
            elif plan.group_by == "month":
                label = invoice.invoice_date.strftime("%Y-%m") if invoice.invoice_date else "Unknown date"
            else:
                label = "All matching items"
            key = (dimension, product_key(label))
            display_names.setdefault(key, label)
            if plan.group_by == "product" and item.product_name:
                display_names[key] = label
            if plan.metric == "vendors":
                vendor_invoices[(dimension, key[1], period)].add(invoice.id)
                amount = Decimal(len(vendor_invoices[(dimension, key[1], period)]))
                values[key][period] = amount
            else:
                values[key][period] += amount
            seen[key][period] = True
            refs.append((key, BusinessReference(
                invoice_id=invoice.id, line_item_id=item.id, invoice_date=invoice.invoice_date,
                invoice_number=invoice.invoice_number, vendor_name=invoice.vendor_name,
                description=item.description, product_name=name, currency=invoice.currency,
                total_price=item.total_price, quantity=item.quantity, unit=item.unit,
                quantity_confirmed=item.quantity_confirmed,
            )))

    lines = []
    displayed_keys: set[tuple[str, str]] = set()
    dimensions = sorted({key[0] for key in values})
    for dimension in dimensions:
        keys = [key for key in values if key[0] == dimension]
        keys.sort(
            key=lambda key: (seen[key][0], values[key][0], display_names[key]),
            reverse=plan.sort == "desc",
        )
        entries = []
        for key in keys[:plan.limit]:
            displayed_keys.add(key)
            primary = f"{values[key][0]:.2f}" if seen[key][0] else "no recorded values"
            if plan.compare_start_date:
                previous = f"{values[key][1]:.2f}" if seen[key][1] else "no recorded values"
                entries.append(f"{display_names[key]}: {primary} vs {previous}")
            else:
                entries.append(f"{display_names[key]}: {primary}")
        lines.append(f"{dimension}: " + "; ".join(entries))
        if len(keys) > plan.limit:
            lines.append(f"{dimension}: showing {plan.limit} of {len(keys)} groups.")
    answer = " | ".join(lines) if lines else "No matching records with enough confirmed line-item data."
    if not lines and unknown_ids:
        answer += (
            f" {len(unknown_ids)} document(s) in this period are still of type Unknown. Open them in Review, set the "
            "Document type (Sale or Purchase)"
            + (", confirm each quantity and unit" if plan.metric == "quantity" else "")
            + " and press Save & Verify; then ask again."
        )
    notes = [
        "Amounts use recorded line totals; invoice-level tax and discounts are not allocated. "
        "Line totals may already include adjustments. Return documents subtract their recorded values.",
        "Products are grouped by their reviewed product group, or by description; only case and whitespace are normalized.",
    ]
    if plan.metric == "quantity":
        notes.append("Quantities require a confirmed quantity and unit; different units are not combined.")
    if plan.metric == "vendors":
        notes.append("Vendor counts show matching purchase documents, not sales amounts; returns are excluded.")
    if excluded_processing:
        notes.append(f"{excluded_processing} pending, processing, or failed document(s) were excluded.")
    if unknown_ids:
        notes.append(f"{len(unknown_ids)} document(s) with unknown type were excluded; classify them to include them.")
    if undated_ids:
        notes.append(f"{len(undated_ids)} document(s) without dates were excluded from the selected periods.")
    if empty_ids:
        notes.append(f"{len(empty_ids)} document(s) have no line items.")
    if missing_value:
        notes.append(f"{missing_value} matching line item(s) have no recorded line total and were excluded.")
    if missing_product:
        notes.append(f"{missing_product} line item(s) have no product description and were excluded.")
    if unconfirmed_quantity:
        notes.append(f"{unconfirmed_quantity} matching line item(s) have unconfirmed quantities or units and were excluded.")
    displayed_refs = [reference for key, reference in refs if key in displayed_keys]
    if len(displayed_refs) > 50:
        notes.append(f"Showing 50 of {len(displayed_refs)} contributing line-item references for the displayed groups.")
    return ReceiptAnswer(
        answer=answer + " " + " ".join(notes),
        filters_applied=True, start_date=plan.start_date, end_date=plan.end_date,
        compare_start_date=plan.compare_start_date, compare_end_date=plan.compare_end_date,
        currency=plan.currency, vendor=plan.vendor, category=plan.category,
        operation="business", group_by=plan.group_by, business_type=base_type,
        metric=plan.metric, product=plan.product, line_references=displayed_refs[:50],
    )
