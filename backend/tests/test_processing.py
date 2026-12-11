from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Invoice
from app.routers import invoices as invoice_router
from app.services.processing import fail_interrupted_invoices


def make_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def test_interrupted_uploads_are_failed_and_can_be_retried():
    with make_session() as db:
        pending = Invoice(
            file_name="pending.jpg",
            file_path="pending.jpg",
            mime_type="image/jpeg",
            status="pending",
        )
        processing = Invoice(
            file_name="processing.pdf",
            file_path="processing.pdf",
            mime_type="application/pdf",
            status="processing",
        )
        verified = Invoice(
            file_name="verified.jpg",
            file_path="verified.jpg",
            mime_type="image/jpeg",
            status="verified",
        )
        db.add_all([pending, processing, verified])
        db.commit()

        assert fail_interrupted_invoices(db) == 2
        db.refresh(pending)
        db.refresh(processing)
        db.refresh(verified)
        assert pending.status == "failed"
        assert processing.status == "failed"
        assert "Retry extraction" in pending.validation_notes
        assert verified.status == "verified"


def test_extraction_timeout_marks_invoice_failed(monkeypatch):
    with make_session() as db:
        invoice = Invoice(
            file_name="slow.jpg",
            file_path="slow.jpg",
            mime_type="image/jpeg",
            status="pending",
        )
        db.add(invoice)
        db.commit()
        invoice_id = invoice.id

        monkeypatch.setattr(invoice_router, "SessionLocal", lambda: db)

        def timeout_extraction(*_args):
            raise TimeoutError("Gemini request timed out")

        monkeypatch.setattr(invoice_router, "extract_invoice_data", timeout_extraction)

        invoice_router.process_invoice(invoice_id)

        failed = db.get(Invoice, invoice_id)
        assert failed is not None
        assert failed.status == "failed"
        assert "timed out" in failed.validation_notes
