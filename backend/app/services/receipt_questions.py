from collections import defaultdict
from datetime import date
from decimal import Decimal
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, LineItem
from app.schemas import ReceiptAnswer, ReceiptQueryPlan, ReceiptReference
from app.services import answer_cache
from app.services.answer_cache import normalize_question
from app.services.assistant_chat import general_reply
from app.services.receipt_planner import plan_question
from app.services.business_questions import execute_business_plan


MOST_SOLD = re.compile(
    r"\b(?:most\s+sold|sold\s+(?:the\s+)?most|best[\s-]*selling)\b"
    r"|(?:sab\s*se|sub\s*se|sabse|subse).{0,35}(?:bik|bech|sales)"
    r"|sales.{0,35}(?:sab\s*se|sub\s*se|sabse|subse)",
    re.IGNORECASE,
)
METRIC = re.compile(
    r"\b(?:units?|quantity|qty|revenue|amount|money|value|rupees?|sales\s+amount|tadaad|paisa|paison|rupay|rupiya)\b",
    re.IGNORECASE,
)


def answer_receipt_question(
    db: Session, owner_id: str, question: str, today: date, history: list[str] | None = None
) -> ReceiptAnswer:
    if history and re.fullmatch(r"\s*(?:units?|quantity|qty|revenue|amount|money|tadaad|paisa|paison)\s*[.!?]?\s*", question, re.IGNORECASE):
        previous = history[-1]
        if MOST_SOLD.search(previous) and not METRIC.search(previous):
            question = f"{previous} (by {question.strip()})"
    if MOST_SOLD.search(question) and not METRIC.search(question):
        return ReceiptAnswer(answer="Do you mean the most units sold or the highest sales revenue?")

    # Short or follow-up questions depend on the previous question, so it becomes part of the cache key.
    context = history[-1] if history and len(question.split()) <= 4 else ""
    question_key = f"q|{today.isoformat()}|{normalize_question(context)}|{normalize_question(question)}"
    cached = answer_cache.get(owner_id, question_key)
    if cached:
        return cached
    version = answer_cache.version(owner_id)
    plan = plan_question(question, history or [], today)
    if plan.operation == "clarify":
        return ReceiptAnswer(
            answer=plan.clarification or "Please clarify your question about your receipts."
        )
    if plan.operation == "general":
        answer = ReceiptAnswer(answer=general_reply(db, owner_id, question, history or []), operation="general")
        answer_cache.put(owner_id, question_key, answer, version)
        return answer
    if plan.group_by == "product":
        if plan.operation != "business":
            return ReceiptAnswer(answer="Please clarify whether you want product sales or purchases, and whether to compare amounts or units.")
    # A differently worded question that resolves to the same plan skips the database work.
    plan_key = f"p|{plan.model_dump_json()}"
    answer = answer_cache.get(owner_id, plan_key)
    if answer is None:
        answer = execute_receipt_plan(db, owner_id, plan)
        answer_cache.put(owner_id, plan_key, answer, version)
    answer_cache.put(owner_id, question_key, answer, version)
    return answer



def execute_receipt_plan(db: Session, owner_id: str, plan: ReceiptQueryPlan) -> ReceiptAnswer:
    if plan.operation == "business":
        return execute_business_plan(db, owner_id, plan)
    filters = [
        Invoice.owner_id == owner_id,
        Invoice.status.in_(("verified", "needs_review")),
    ]
    if plan.currency:
        filters.append(func.upper(Invoice.currency) == plan.currency)
    if plan.category:
        filters.append(func.lower(Invoice.category) == plan.category.casefold())
    if plan.vendor:
        filters.append(Invoice.vendor_name.icontains(plan.vendor, autoescape=True))
    if plan.item_description:
        filters.append(Invoice.line_items.any(LineItem.description.icontains(plan.item_description, autoescape=True)))

    missing_dates = 0
    if plan.start_date or plan.end_date:
        missing_dates = db.scalar(select(func.count()).select_from(Invoice).where(*filters, Invoice.invoice_date.is_(None))) or 0
    if plan.start_date:
        filters.append(Invoice.invoice_date >= plan.start_date)
    if plan.end_date:
        filters.append(Invoice.invoice_date <= plan.end_date)
    date_order = Invoice.invoice_date.asc() if plan.operation == "list" and plan.sort == "asc" else Invoice.invoice_date.desc()
    records = list(db.scalars(select(Invoice).where(*filters).order_by(date_order, Invoice.id)))
    pending = db.scalar(
        select(func.count()).select_from(Invoice).where(
            Invoice.owner_id == owner_id, Invoice.status.in_(("pending", "processing", "failed"))
        )
    ) or 0

    notes = []
    if missing_dates:
        notes.append(f"{missing_dates} matching record(s) lack dates and were excluded.")
    if pending:
        notes.append(f"{pending} of your documents are pending, processing, or failed and were excluded.")
    if (plan.category or plan.group_by == "category") and any(not invoice.category_confirmed for invoice in records):
        notes.append("Results include suggested categories that have not been confirmed.")
    if plan.item_description:
        notes.append("Item matching filters whole invoices; amounts are invoice amounts, not item totals.")

    group = lambda invoice: (
        (invoice.vendor_name or "Unknown vendor") if plan.group_by == "vendor"
        else (invoice.category or "Uncategorized") if plan.group_by == "category"
        else (invoice.invoice_date.strftime("%Y-%m") if invoice.invoice_date else "Unknown date")
        if plan.group_by == "month" else "All records"
    )
    included = records
    if plan.operation == "list":
        included = records[:plan.limit]
        if not included:
            answer = "No matching records."
        else:
            lines = [
                f"{item.vendor_name or 'Unknown vendor'} · {item.invoice_number or item.id} · "
                f"{item.invoice_date or 'date unknown'} · {item.currency} "
                f"{item.total_amount if item.total_amount is not None else 'amount unknown'}"
                for item in included
            ]
            answer = f"Found {len(records)} matching invoice(s); showing {len(included)}: " + "; ".join(lines)
    elif plan.operation == "count":
        grouped_counts: dict[str, int] = defaultdict(int)
        for item in records:
            grouped_counts[group(item)] += 1
        ranked_counts = sorted(grouped_counts.items(), key=lambda row: (row[1], row[0]), reverse=plan.sort == "desc")
        answer = (
            f"Found {len(records)} matching invoice(s). " +
            "; ".join(f"{name}: {count}" for name, count in ranked_counts[:plan.limit])
        ) if records else "No matching records."
        if len(ranked_counts) > plan.limit:
            notes.append(f"Showing {plan.limit} of {len(ranked_counts)} groups.")
    else:
        grouped: dict[str, dict[str, list[Decimal]]] = defaultdict(lambda: defaultdict(list))
        missing_amount = 0
        for item in records:
            amount = getattr(item, plan.amount_field)
            if amount is None:
                missing_amount += 1
            else:
                grouped[item.currency.upper()][group(item)].append(amount)
        if missing_amount:
            notes.append(f"{missing_amount} matching record(s) without {plan.amount_field.replace('_', ' ')} were excluded from calculations.")
        lines = []
        for currency, groups in sorted(grouped.items()):
            results = []
            for name, amounts in groups.items():
                value = (
                    sum(amounts, Decimal("0")) if plan.operation == "sum"
                    else sum(amounts, Decimal("0")) / len(amounts) if plan.operation == "average"
                    else min(amounts) if plan.operation == "minimum"
                    else max(amounts)
                )
                results.append((name, value))
            results.sort(key=lambda row: (row[1], row[0]), reverse=plan.sort == "desc")
            lines.append(f"{currency}: " + "; ".join(f"{name} {value:.2f}" for name, value in results[:plan.limit]))
            if len(results) > plan.limit:
                notes.append(f"{currency}: showing {plan.limit} of {len(results)} groups.")
        answer = (
            f"{plan.operation.capitalize()} of {plan.amount_field.replace('_', ' ')} by {plan.group_by}: "
            + " | ".join(lines)
        ) if lines else "No matching records with an amount to calculate."

    if len(included) > 50:
        notes.append(f"Showing 50 of {len(included)} matching invoice references.")
    if notes:
        answer += " " + " ".join(notes)
    return ReceiptAnswer(
        answer=answer,
        filters_applied=True,
        start_date=plan.start_date,
        end_date=plan.end_date,
        currency=plan.currency,
        category=plan.category,
        vendor=plan.vendor,
        item_description=plan.item_description,
        operation=plan.operation,
        group_by=plan.group_by,
        amount_field=plan.amount_field,
        references=[ReceiptReference.model_validate(item) for item in included[:50]],
    )
