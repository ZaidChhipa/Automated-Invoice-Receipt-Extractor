import logging
import mimetypes
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth_dependencies import get_current_user
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models import Invoice, LineItem, User
from app.schemas import ExportRequest, InvoiceExtraction, InvoiceInsights, InvoiceRead, InvoiceUpdate
from app.services import answer_cache
from app.services.categorization import remember_category, suggest_category
from app.services.exporter import export_csv, export_xlsx
from app.services.extractor import extract_invoice_data
from app.services.insights import invoice_insights
from app.services.validator import validate_extraction


router = APIRouter()
logger = logging.getLogger(__name__)
SUPPORTED_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


def _apply_extraction(invoice: Invoice, extracted: InvoiceExtraction) -> None:
    for field in (
        "vendor_name", "vendor_address", "invoice_number", "invoice_date", "due_date",
        "currency", "subtotal", "tax_amount", "discount_amount", "total_amount",
        "payment_method", "category", "confidence_notes",
    ):
        value = getattr(extracted, field)
        if field in {"subtotal", "tax_amount", "discount_amount", "total_amount"} and value is not None:
            value = round(value, 2)
        setattr(invoice, field, value)
    invoice.line_items.clear()
    invoice.line_items.extend([
        LineItem(
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            total_price=item.line_total,
        )
        for item in extracted.line_items
    ])


def process_invoice(invoice_id: str) -> None:
    db = SessionLocal()
    owner_id: str | None = None
    try:
        invoice = db.get(Invoice, invoice_id)
        if invoice is None:
            return
        owner_id = invoice.owner_id
        invoice.status = "processing"
        db.commit()
        logger.info("Starting extraction for invoice %s (%s)", invoice_id, invoice.mime_type)
        try:
            extracted = extract_invoice_data(invoice.file_path, invoice.mime_type)
            notes = validate_extraction(extracted, db, exclude_id=invoice.id, owner_id=invoice.owner_id)
            _apply_extraction(invoice, extracted)
            invoice.category = suggest_category(db, invoice.owner_id, invoice.vendor_name, invoice.category)
            invoice.category_confirmed = False
            invoice.validation_notes = "\n".join(notes) or None
            invoice.status = "needs_review" if notes else "verified"
            db.commit()
            logger.info("Extraction completed for invoice %s with status %s", invoice_id, invoice.status)
        except Exception as exc:
            db.rollback()
            logger.exception("Extraction failed for invoice %s", invoice_id)
            failed = db.get(Invoice, invoice_id)
            if failed is not None:
                failed.status = "failed"
                failed.validation_notes = f"Extraction failed: {exc}"
                db.commit()
    finally:
        answer_cache.invalidate(owner_id)
        db.close()


def _filtered_invoices(
    db: Session,
    owner_id: str,
    status: str | None,
    start_date: date | None,
    end_date: date | None,
    search: str | None,
    category: str | None,
) -> list[Invoice]:
    query = select(Invoice).options(selectinload(Invoice.line_items)).where(
        Invoice.owner_id == owner_id
    ).order_by(Invoice.created_at.desc())
    if status:
        query = query.where(Invoice.status == status)
    if start_date:
        query = query.where(Invoice.invoice_date >= start_date)
    if end_date:
        query = query.where(Invoice.invoice_date <= end_date)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(or_(Invoice.vendor_name.ilike(pattern), Invoice.invoice_number.ilike(pattern)))
    if category:
        query = query.where(Invoice.category.ilike(category))
    return list(db.scalars(query).unique())


@router.post("/upload", response_model=list[InvoiceRead], status_code=202)
async def upload_invoices(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one file.")
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="Upload no more than 20 files at a time.")
    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    created: list[Invoice] = []
    saved_paths: list[Path] = []
    try:
        for upload in files:
            original_name = Path(upload.filename or "document").name
            extension = Path(original_name).suffix.lower()
            if extension not in SUPPORTED_TYPES:
                raise HTTPException(
                    status_code=415,
                    detail=f"{original_name}: unsupported file type. Use JPG, PNG, WEBP, or PDF.",
                )
            content = await upload.read(settings.max_upload_bytes + 1)
            if not content:
                raise HTTPException(status_code=400, detail=f"{original_name}: file is empty.")
            if len(content) > settings.max_upload_bytes:
                raise HTTPException(status_code=413, detail=f"{original_name}: file exceeds 10 MB.")
            stored_name = f"{uuid.uuid4().hex}{extension}"
            path = settings.upload_dir / stored_name
            path.write_bytes(content)
            saved_paths.append(path)
            invoice = Invoice(
                file_name=original_name[:255],
                file_path=str(path.resolve()),
                mime_type=SUPPORTED_TYPES[extension] or mimetypes.guess_type(original_name)[0],
                status="pending",
                owner_id=user.id,
            )
            db.add(invoice)
            created.append(invoice)
        db.commit()
        answer_cache.invalidate(user.id)
        for invoice in created:
            db.refresh(invoice)
            background_tasks.add_task(process_invoice, invoice.id)
        return created
    except Exception:
        db.rollback()
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise


@router.get("", response_model=list[InvoiceRead])
def list_invoices(
    status: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if status and status not in {"pending", "processing", "verified", "needs_review", "failed"}:
        raise HTTPException(status_code=400, detail="Invalid invoice status.")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must be on or before end_date.")
    return _filtered_invoices(db, user.id, status, start_date, end_date, search, category)


@router.get("/export/xlsx")
def download_xlsx(
    status: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoices = _filtered_invoices(db, user.id, status, start_date, end_date, search, category)
    stream = export_xlsx(db, user.id, [invoice.id for invoice in invoices])
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="invoices_export.xlsx"'},
    )


@router.get("/export/csv")
def download_csv(
    status: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoices = _filtered_invoices(db, user.id, status, start_date, end_date, search, category)
    stream = export_csv(db, user.id, [invoice.id for invoice in invoices])
    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="invoices_export.csv"'},
    )


@router.post("/export")
def export_selected(
    request: ExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice_ids = request.invoice_ids if request.invoice_ids is not None else request.document_ids
    if request.format == "xlsx":
        return StreamingResponse(
            export_xlsx(db, user.id, invoice_ids),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="invoices_export.xlsx"'},
        )
    stream = export_csv(db, user.id, invoice_ids)
    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="invoices_export.csv"'},
    )


@router.post("/{invoice_id}/retry", response_model=InvoiceRead, status_code=202)
def retry_invoice(
    invoice_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.owner_id == user.id))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if invoice.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed invoices can be retried.")
    if not Path(invoice.file_path).is_file():
        raise HTTPException(status_code=404, detail="The uploaded document is no longer available.")
    invoice.status = "pending"
    invoice.validation_notes = None
    db.commit()
    db.refresh(invoice)
    answer_cache.invalidate(user.id)
    background_tasks.add_task(process_invoice, invoice.id)
    return invoice


@router.get("/{invoice_id}", response_model=InvoiceRead)
def get_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice = db.scalar(
        select(Invoice).options(selectinload(Invoice.line_items)).where(
            Invoice.id == invoice_id, Invoice.owner_id == user.id
        )
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return invoice


@router.get("/{invoice_id}/insights", response_model=InvoiceInsights)
def get_invoice_insights(
    invoice_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.owner_id == user.id))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return invoice_insights(db, invoice, user.id)


@router.put("/{invoice_id}", response_model=InvoiceRead)
def update_invoice(
    invoice_id: str,
    payload: InvoiceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice = db.scalar(
        select(Invoice).options(selectinload(Invoice.line_items)).where(
            Invoice.id == invoice_id, Invoice.owner_id == user.id
        )
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    previous_category = invoice.category
    previous_vendor = invoice.vendor_name
    if "document_type" in payload.model_fields_set:
        invoice.document_type = payload.document_type
    for field in (
        "vendor_name", "vendor_address", "invoice_number", "invoice_date", "due_date",
        "currency", "subtotal", "tax_amount", "discount_amount", "total_amount",
        "payment_method", "category",
    ):
        setattr(invoice, field, getattr(payload, field))
    if payload.approve:
        invoice.category = (invoice.category or "").strip() or None
        invoice.category_confirmed = invoice.category is not None
        remember_category(db, user.id, invoice.vendor_name, invoice.category)
    elif invoice.category != previous_category or invoice.vendor_name != previous_vendor:
        invoice.category_confirmed = False

    existing = {item.id: item for item in invoice.line_items}
    updated_items: list[LineItem] = []
    for item_data in payload.line_items:
        if item_data.id and item_data.id in existing:
            item = existing[item_data.id]
        else:
            item = LineItem(invoice_id=invoice.id, description=item_data.description)
        previous_quantity = item.quantity
        previous_unit = item.unit
        if item.description != item_data.description and "product_name" not in item_data.model_fields_set:
            item.product_name = None
        item.description = item_data.description
        item.quantity = item_data.quantity
        item.unit_price = item_data.unit_price
        item.total_price = item_data.total_price
        if "product_name" in item_data.model_fields_set:
            item.product_name = (item_data.product_name or "").strip() or None
        if "unit" in item_data.model_fields_set:
            item.unit = (item_data.unit or "").strip() or None
        if "quantity_confirmed" in item_data.model_fields_set:
            item.quantity_confirmed = item_data.quantity_confirmed
        elif item.quantity != previous_quantity or item.unit != previous_unit:
            item.quantity_confirmed = False
        updated_items.append(item)
    invoice.line_items = updated_items

    extracted = InvoiceExtraction(
        vendor_name=invoice.vendor_name,
        vendor_address=invoice.vendor_address,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        currency=invoice.currency,
        subtotal=float(invoice.subtotal) if invoice.subtotal is not None else None,
        tax_amount=float(invoice.tax_amount) if invoice.tax_amount is not None else None,
        discount_amount=float(invoice.discount_amount or 0),
        total_amount=float(invoice.total_amount) if invoice.total_amount is not None else None,
        payment_method=invoice.payment_method,
        category=invoice.category or "Other",
        line_items=[
            {
                "description": item.description,
                "quantity": float(item.quantity),
                "unit_price": float(item.unit_price) if item.unit_price is not None else None,
                "line_total": float(item.total_price) if item.total_price is not None else None,
            }
            for item in updated_items
        ],
    )
    notes = validate_extraction(extracted, db, exclude_id=invoice.id, owner_id=user.id)
    invoice.validation_notes = "\n".join(notes) or None
    invoice.status = "verified" if payload.approve else ("needs_review" if notes else "verified")
    db.commit()
    db.refresh(invoice)
    answer_cache.invalidate(user.id)
    return invoice


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.owner_id == user.id))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    path = Path(invoice.file_path).resolve()
    upload_root = get_settings().upload_dir.resolve()
    if path.parent == upload_root and path.is_file():
        path.unlink()
    db.delete(invoice)
    db.commit()
    answer_cache.invalidate(user.id)
