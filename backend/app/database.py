from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _create_engine():
    url = get_settings().database_url
    options = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=options, pool_pre_ping=True)


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def initialize_database() -> None:
    # Create the users table first, then add a nullable owner column to existing databases.
    Base.metadata.tables["users"].create(bind=engine, checkfirst=True)
    inspector = inspect(engine)
    if inspector.has_table("invoices"):
        columns = {column["name"] for column in inspector.get_columns("invoices")}
        with engine.begin() as connection:
            if "owner_id" not in columns:
                connection.exec_driver_sql("ALTER TABLE invoices ADD COLUMN owner_id VARCHAR(36)")
            if "category_confirmed" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE invoices ADD COLUMN category_confirmed BOOLEAN NOT NULL DEFAULT FALSE"
                )
            if "document_type" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE invoices ADD COLUMN document_type VARCHAR(20) NOT NULL DEFAULT 'unknown'"
                )
    if inspector.has_table("line_items"):
        columns = {column["name"] for column in inspector.get_columns("line_items")}
        with engine.begin() as connection:
            if "product_name" not in columns:
                connection.exec_driver_sql("ALTER TABLE line_items ADD COLUMN product_name VARCHAR(255)")
            if "unit" not in columns:
                connection.exec_driver_sql("ALTER TABLE line_items ADD COLUMN unit VARCHAR(50)")
            if "quantity_confirmed" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE line_items ADD COLUMN quantity_confirmed BOOLEAN NOT NULL DEFAULT FALSE"
                )
    Base.metadata.create_all(bind=engine)


def get_db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
