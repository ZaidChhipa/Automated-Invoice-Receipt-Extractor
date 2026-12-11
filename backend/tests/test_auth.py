from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app import database
from app.models import Invoice
from app.routers.auth import router as auth_router
from app.routers.files import router as files_router
from app.routers.invoices import router as invoices_router


def build_test_app(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_secret_key", "test-only-signing-key-with-at-least-32-characters")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_db():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(invoices_router, prefix="/api/invoices")
    app.include_router(files_router, prefix="/uploads")
    app.dependency_overrides[get_db] = override_db
    return app, engine


def test_signup_login_and_private_invoice_data(monkeypatch):
    app, engine = build_test_app(monkeypatch)
    with TestClient(app) as first_client, TestClient(app) as second_client:
        assert first_client.get("/api/auth/me").status_code == 200
        assert first_client.get("/api/auth/me").json() is None
        assert first_client.get("/api/invoices").status_code == 401
        response = first_client.post(
            "/api/auth/signup",
            json={
                "email": "OWNER@example.com",
                "full_name": "  Workspace Owner  ",
                "password": "a-secure-password-123",
            },
        )
        assert response.status_code == 201
        owner = response.json()
        assert owner["email"] == "owner@example.com"
        assert owner["full_name"] == "Workspace Owner"
        assert "httponly" in response.headers["set-cookie"].lower()
        assert first_client.get("/api/auth/me").json()["id"] == owner["id"]

        with Session(engine) as db:
            invoice = Invoice(
                owner_id=owner["id"],
                file_name="private.pdf",
                file_path="private.pdf",
                mime_type="application/pdf",
                vendor_name="Private Vendor",
                status="verified",
            )
            db.add(invoice)
            db.commit()
            invoice_id = invoice.id

        assert first_client.get("/api/invoices").json()[0]["id"] == invoice_id
        assert second_client.post(
            "/api/auth/signup",
            json={
                "email": "another@example.com",
                "full_name": "Another User",
                "password": "a-different-password-456",
            },
        ).status_code == 201
        assert second_client.get("/api/invoices").json() == []
        assert second_client.get(f"/api/invoices/{invoice_id}").status_code == 404
        assert second_client.delete(f"/api/invoices/{invoice_id}").status_code == 404
        exported = second_client.post(
            "/api/invoices/export",
            json={"invoice_ids": [invoice_id], "format": "csv"},
        )
        assert exported.status_code == 200
        assert "Private Vendor" not in exported.text
        assert first_client.post("/api/auth/logout").status_code == 204
        assert first_client.get("/api/invoices").status_code == 401


def test_first_account_claims_legacy_invoices_and_signup_enforces_password_length(monkeypatch):
    app, engine = build_test_app(monkeypatch)
    with Session(engine) as db:
        legacy = Invoice(
            file_name="legacy.pdf",
            file_path="legacy.pdf",
            mime_type="application/pdf",
            status="verified",
        )
        db.add(legacy)
        db.commit()
        legacy_id = legacy.id

    with TestClient(app) as client:
        invalid = client.post(
            "/api/auth/signup",
            json={"email": "short@example.com", "full_name": "Short", "password": "short"},
        )
        assert invalid.status_code == 422
        created = client.post(
            "/api/auth/signup",
            json={
                "email": "first@example.com",
                "full_name": "First User",
                "password": "a-secure-password-123",
            },
        )
        assert created.status_code == 201
        rows = client.get("/api/invoices").json()
        assert [row["id"] for row in rows] == [legacy_id]


def test_existing_database_gets_owner_column_without_losing_invoice_rows(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE invoices (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO invoices (id) VALUES ('legacy-id')")
    monkeypatch.setattr(database, "engine", engine)

    database.initialize_database()

    with engine.connect() as connection:
        columns = {column["name"] for column in inspect(engine).get_columns("invoices")}
        assert "owner_id" in columns
        assert "category_confirmed" in columns
        assert connection.exec_driver_sql("SELECT id FROM invoices").scalar_one() == "legacy-id"
