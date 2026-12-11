from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator, model_validator


InvoiceStatus = Literal["pending", "processing", "verified", "needs_review", "failed"]
DocumentType = Literal["unknown", "sale", "purchase", "sale_return", "purchase_return"]


class SignupRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required.")
        return value


class AuthCredentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(BaseModel):
    id: str
    email: EmailStr
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class ExtractedLineItem(BaseModel):
    description: str
    quantity: float = 1
    unit_price: float | None = None
    line_total: float | None = None


class InvoiceExtraction(BaseModel):
    vendor_name: str | None = None
    vendor_address: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str = "USD"
    subtotal: float | None = None
    tax_amount: float | None = None
    discount_amount: float | None = None
    total_amount: float | None = None
    payment_method: str | None = None
    category: str = "Other"
    confidence_notes: str | None = None
    line_items: list[ExtractedLineItem] = Field(default_factory=list)


class LineItemUpdate(BaseModel):
    id: str | None = None
    description: str = Field(min_length=1, max_length=2000)
    quantity: Decimal = Field(default=Decimal("1"), ge=0)
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    product_name: str | None = Field(default=None, max_length=255)
    unit: str | None = Field(default=None, max_length=50)
    quantity_confirmed: bool = False

    @model_validator(mode="after")
    def require_unit_for_confirmed_quantity(self):
        if self.quantity_confirmed and not (self.unit and self.unit.strip()):
            raise ValueError("A unit is required when confirming a quantity.")
        return self


class InvoiceUpdate(BaseModel):
    document_type: DocumentType = "unknown"
    vendor_name: str | None = None
    vendor_address: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str = Field(default="USD", min_length=1, max_length=10)
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    discount_amount: Decimal | None = None
    total_amount: Decimal | None = None
    payment_method: str | None = None
    category: str | None = Field(default=None, max_length=100)
    line_items: list[LineItemUpdate] = Field(default_factory=list)
    approve: bool = False


class LineItemRead(BaseModel):
    id: str
    description: str
    quantity: Decimal
    unit_price: Decimal | None
    total_price: Decimal | None
    product_name: str | None
    unit: str | None
    quantity_confirmed: bool

    model_config = ConfigDict(from_attributes=True)


class InvoiceRead(BaseModel):
    id: str
    file_name: str
    file_path: str
    mime_type: str
    document_type: DocumentType
    vendor_name: str | None
    vendor_address: str | None
    invoice_number: str | None
    invoice_date: date | None
    due_date: date | None
    currency: str
    subtotal: Decimal | None
    tax_amount: Decimal | None
    discount_amount: Decimal | None
    total_amount: Decimal | None
    payment_method: str | None
    category: str | None
    category_confirmed: bool
    confidence_notes: str | None
    status: InvoiceStatus
    validation_notes: str | None
    created_at: datetime
    line_items: list[LineItemRead]

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("file_path")
    def serialize_file_path(self, value: str) -> str:
        return f"/uploads/{Path(value).name}"


class ExportRequest(BaseModel):
    invoice_ids: list[str] | None = None
    document_ids: list[str] | None = None
    format: Literal["xlsx", "csv"] = "xlsx"


class InvoiceWarning(BaseModel):
    kind: Literal["duplicate", "unusual_total", "arithmetic"]
    message: str
    related_invoice_ids: list[str] = Field(default_factory=list)


class InvoiceInsights(BaseModel):
    warnings: list[InvoiceWarning]


class ReceiptQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("history")
    @classmethod
    def validate_history(cls, value: list[str]) -> list[str]:
        if any(not item.strip() or len(item) > 500 for item in value):
            raise ValueError("Each previous question must contain 1 to 500 characters.")
        return value


class ReceiptQueryPlan(BaseModel):
    operation: Literal["sum", "count", "average", "minimum", "maximum", "list", "business", "general", "clarify"]
    group_by: Literal["none", "vendor", "category", "month", "product"] = "none"
    amount_field: Literal["total_amount", "subtotal", "tax_amount", "discount_amount"] = "total_amount"
    start_date: date | None = None
    end_date: date | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    category: str | None = Field(default=None, min_length=1, max_length=100)
    vendor: str | None = Field(default=None, min_length=1, max_length=255)
    item_description: str | None = Field(default=None, min_length=1, max_length=200)
    sort: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=10, ge=1, le=50)
    clarification: str | None = Field(default=None, max_length=300)
    business_type: Literal["sale", "purchase"] | None = None
    metric: Literal["amount", "quantity", "vendors"] | None = None
    product: str | None = Field(default=None, min_length=1, max_length=255)
    compare_start_date: date | None = None
    compare_end_date: date | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator("end_date")
    @classmethod
    def validate_date_range(cls, value: date | None, info) -> date | None:
        start = info.data.get("start_date")
        if value and start and value < start:
            raise ValueError("End date must be on or after start date.")
        return value

    @model_validator(mode="after")
    def validate_comparison(self):
        if bool(self.compare_start_date) != bool(self.compare_end_date):
            raise ValueError("Both comparison dates are required.")
        if self.compare_start_date and self.compare_end_date:
            if not self.start_date or not self.end_date:
                raise ValueError("Both primary dates are required for comparisons.")
            if self.compare_end_date < self.compare_start_date:
                raise ValueError("Comparison end date must be on or after start date.")
            if self.start_date <= self.compare_end_date and self.compare_start_date <= self.end_date:
                raise ValueError("Comparison periods must not overlap.")
        return self


class ReceiptReference(BaseModel):
    id: str
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    currency: str
    total_amount: Decimal | None

    model_config = ConfigDict(from_attributes=True)


class BusinessReference(BaseModel):
    invoice_id: str
    line_item_id: str
    invoice_date: date | None
    invoice_number: str | None
    vendor_name: str | None
    description: str
    product_name: str
    currency: str
    total_price: Decimal | None
    quantity: Decimal
    unit: str | None
    quantity_confirmed: bool


class ReceiptAnswer(BaseModel):
    answer: str
    filters_applied: bool = False
    start_date: date | None = None
    end_date: date | None = None
    currency: str | None = None
    category: str | None = None
    vendor: str | None = None
    item_description: str | None = None
    operation: str | None = None
    group_by: str | None = None
    amount_field: str | None = None
    business_type: str | None = None
    metric: str | None = None
    compare_start_date: date | None = None
    compare_end_date: date | None = None
    product: str | None = None
    references: list[ReceiptReference] = Field(default_factory=list)
    line_references: list[BusinessReference] = Field(default_factory=list)
    cached: bool = False