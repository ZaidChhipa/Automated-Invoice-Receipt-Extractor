from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Invoice
from app.schemas import InvoiceExtraction
from app.services.validator import validate_extraction


def make_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def test_valid_totals_have_no_warnings():
    with make_session() as db:
        data = InvoiceExtraction(
            vendor_name="Acme",
            invoice_date=date(2025, 1, 1),
            subtotal=100,
            tax_amount=5,
            total_amount=105,
        )
        assert validate_extraction(data, db) == []


def test_math_and_missing_fields_are_reported():
    with make_session() as db:
        data = InvoiceExtraction(subtotal=100, tax_amount=5, total_amount=120)
        notes = validate_extraction(data, db)
        assert "Vendor name is missing." in notes
        assert "Invoice date is missing." in notes
        assert any("does not match the total" in note for note in notes)


def test_matching_vendor_number_and_total_is_duplicate():
    with make_session() as db:
        db.add(Invoice(
            file_name="prior.pdf",
            file_path="prior.pdf",
            mime_type="application/pdf",
            vendor_name="Acme",
            invoice_number="A-1",
            total_amount=Decimal("10.00"),
            status="verified",
        ))
        db.commit()
        data = InvoiceExtraction(
            vendor_name="ACME",
            invoice_number="A-1",
            invoice_date=date(2025, 1, 1),
            subtotal=10,
            tax_amount=0,
            total_amount=10,
        )
        assert any("duplicate" in note.lower() for note in validate_extraction(data, db))
