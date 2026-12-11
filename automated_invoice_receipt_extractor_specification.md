# Project Specification: Automated Invoice & Receipt Extractor (AI-Powered Micro-SaaS)

## 1. Executive Summary
**Product Name:** AutoBill / ReceiptFlow (Working Title)  
**Objective:** A lightweight, scalable web application that allows users (small businesses, accountants, freelancers) to upload images or PDFs of invoices and receipts, automatically extracts structured financial data using a multimodal LLM API, validates the extracted values, provides a side-by-side verification UI, and exports clean datasets to Excel (`.xlsx`) or `.csv` using `pandas` and `openpyxl`.

---

## 2. Tech Stack Architecture

### 2.1 Frontend
* **Framework:** React 18+ (Vite + TypeScript recommended)
* **Styling:** Tailwind CSS + Lucide React (icons)
* **State & Data Fetching:** React state with a typed `fetch`/`XMLHttpRequest` API client
* **Key UI Components:**
  * Drag-and-drop file uploader (`react-dropzone`)
  * Split-screen Document Viewer (Image/PDF preview on left, editable form on right)
  * Data Grid / Dashboard for batch review and export selection
  * Sign-up and sign-in screens with responsive desktop, tablet, and mobile layouts

### 2.2 Backend
* **Framework:** Python 3.11+ with **FastAPI**
* **AI Extraction Engine:** Multimodal LLM API (e.g., Google Gemini Flash or OpenAI GPT-4o-mini / GPT-5-mini) with **Structured Outputs (JSON Schema)**
* **PDF/Image Preprocessing:** `PyMuPDF` (`fitz`) or `pdf2image` + `Pillow` (for converting multi-page PDFs into high-DPI images if required)
* **Data Processing & Export:** `pandas` and `openpyxl` (for generating formatted Excel workbooks with summary & line-item sheets)
* **Validation:** `Pydantic` v2
* **Authentication:** Signed JWT sessions using `PyJWT`; password hashes using Argon2 via `pwdlib`
* **Session transport:** Seven-day HttpOnly, SameSite=Lax cookie; HTTPS deployments enable `AUTH_COOKIE_SECURE`

### 2.3 Database & Storage
* **Database:** SQLite for local development or PostgreSQL for deployment, accessed via SQLAlchemy
* **File Storage:** Local filesystem for the current MVP; uploads are served through an authenticated owner-checked endpoint, not public static hosting
* **Tenant boundary:** Each invoice belongs to one user. List, update, delete, export, duplicate detection, and document preview operations are restricted to the authenticated owner.

---

## 3. Core Functional Requirements

### 3.1 Document Ingestion
* **Supported Formats:** `.jpg`, `.jpeg`, `.png`, `.webp`, `.pdf` (up to 10MB per file).
* **Batch Upload:** Users can upload 1 to 20 receipts/invoices in a single batch.
* **Status Lifecycle:** `PENDING` $\rightarrow$ `PROCESSING` $\rightarrow$ `VERIFIED` or `NEEDS_REVIEW` or `FAILED`.

### 3.2 AI Data Extraction Schema
The Python backend must enforce a strict JSON schema when calling the AI model:

```json
{
  "vendor_name": "string | null",
  "vendor_address": "string | null",
  "invoice_number": "string | null",
  "invoice_date": "YYYY-MM-DD | null",
  "due_date": "YYYY-MM-DD | null",
  "currency": "string (e.g., PKR, USD, EUR)",
  "subtotal": "float | null",
  "tax_amount": "float | null",
  "discount_amount": "float | null",
  "total_amount": "float",
  "payment_method": "string | null",
  "category": "string (e.g., Utilities, Groceries, Office Supplies, Travel, Dining, Other)",
  "confidence_notes": "string | null",
  "line_items": [
    {
      "description": "string",
      "quantity": "float",
      "unit_price": "float",
      "line_total": "float"
    }
  ]
}
```

### 3.3 Rule-Based Validation Engine (Python)
After AI extraction, the backend runs deterministic checks:
1. **Math Verification:** Check if `abs((subtotal + tax_amount - discount_amount) - total_amount) <= 0.05`. If false, flag status as `NEEDS_REVIEW`.
2. **Line Item Sum Check:** Check if sum of `line_items[].line_total` matches `subtotal` (when line items exist).
3. **Missing Critical Fields:** If `vendor_name`, `invoice_date`, or `total_amount` is null/zero, flag as `NEEDS_REVIEW`.
4. **Duplicate Detection:** Query the current user's records for matching `(vendor_name, invoice_number, total_amount)`. Warn user if a duplicate exists.

### 3.4 Human-in-the-Loop Verification UI (React)
* Users click any processed invoice to open a **Split-View Modal/Page**:
  * **Left Pane:** Zoomable/rotatable preview of the uploaded receipt/PDF.
  * **Right Pane:** Editable form pre-filled with AI-extracted fields + dynamic table for `line_items`.
* Visual badges highlight validation warnings (e.g., *"Tax + Subtotal does not match Total"*).
* Clicking **"Approve & Save"** updates the DB record and marks status as `VERIFIED`.
* Users authenticate through sign-up/sign-in screens before accessing the dashboard; passwords are never stored in plaintext.
* Dashboard, uploader, filters, invoice table, and review drawer adapt to desktop, tablet, and mobile screens. The sign-up view is verified at 320px, 390px, and desktop width without horizontal overflow.

### 3.5 Excel & CSV Export Engine (`pandas` + `openpyxl`)
Users can select multiple invoices (or filter by date range/category) and click **Export to Excel**:
* **Sheet 1 (`Invoices_Summary`):** One row per invoice (`Invoice ID`, `Date`, `Vendor`, `Invoice #`, `Category`, `Currency`, `Subtotal`, `Tax`, `Total`, `Status`).
* **Sheet 2 (`Line_Items_Detail`):** Relational breakdown linking `Invoice ID` and `Vendor` to every individual line item.
* **Formatting (`openpyxl`):**
  * Bold header rows with background fill.
  * Auto-adjusted column widths.
  * Currency number formatting (`#,##0.00`).
  * A `SUM` formula row at the bottom of `Subtotal`, `Tax`, and `Total` columns.

---

## 4. Database Schema (SQLAlchemy; SQLite or PostgreSQL)

### Table: `users`
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | Primary Key |
| `email` | `VARCHAR(320)` | Required, unique, normalized to lowercase |
| `full_name` | `VARCHAR(120)` | Required |
| `password_hash` | `VARCHAR(255)` | Required; Argon2 hash produced by `pwdlib` |
| `created_at` | `TIMESTAMP` | Account creation time |

### Table: `invoices`
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | Primary Key |
| `owner_id` | `UUID` | Nullable for legacy migration; set to the owning user for new uploads |
| `file_name` | `VARCHAR(255)` | Original uploaded filename |
| `file_path` | `TEXT` | Storage path or URL |
| `mime_type` | `VARCHAR(50)` | `image/jpeg`, `application/pdf`, etc. |
| `vendor_name` | `VARCHAR(255)` | Nullable |
| `vendor_address` | `TEXT` | Nullable |
| `invoice_number` | `VARCHAR(100)` | Nullable |
| `invoice_date` | `DATE` | Nullable |
| `due_date` | `DATE` | Nullable |
| `currency` | `VARCHAR(10)` | Required; defaults to `'USD'` |
| `subtotal` | `NUMERIC(12,2)` | Nullable |
| `tax_amount` | `NUMERIC(12,2)` | Nullable |
| `discount_amount` | `NUMERIC(12,2)` | Nullable; defaults to zero |
| `total_amount` | `NUMERIC(12,2)` | Nullable |
| `payment_method` | `VARCHAR(100)` | Nullable |
| `category` | `VARCHAR(100)` | Nullable |
| `confidence_notes` | `TEXT` | Nullable |
| `status` | `VARCHAR(30)` | `pending`, `processing`, `needs_review`, `verified`, or `failed` |
| `validation_notes` | `TEXT` | Nullable; newline-separated validation or extraction messages |
| `created_at` | `TIMESTAMP` | UTC creation time |

### Table: `line_items`
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | Primary Key |
| `invoice_id` | `UUID` | Foreign Key $\rightarrow$ `invoices.id` (`ON DELETE CASCADE`) |
| `description` | `TEXT` | Item name/description |
| `quantity` | `NUMERIC(10,2)` | Default `1` |
| `unit_price` | `NUMERIC(12,2)` | Nullable |
| `line_total` | `NUMERIC(12,2)` | Nullable |

---

## 5. API Endpoints Specification (FastAPI)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/auth/signup` | Creates an account, stores an Argon2 password hash, and establishes an HttpOnly session cookie. |
| `POST` | `/api/auth/login` | Verifies credentials and establishes a signed session cookie. |
| `POST` | `/api/auth/logout` | Clears the session cookie. |
| `GET` | `/api/auth/me` | Returns the current user's public account details, or `null` with HTTP 200 when signed out. |
| `POST` | `/api/invoices/upload` | Accepts multipart files, associates each invoice with the authenticated user, and triggers background extraction. |
| `GET` | `/api/invoices` | Lists only the current user's documents with status, date, and search filters. |
| `GET` | `/api/invoices/{id}` | Returns a document only when it belongs to the current user. |
| `PUT` | `/api/invoices/{id}` | Updates the current user's invoice and re-runs validation. |
| `DELETE` | `/api/invoices/{id}` | Deletes the current user's invoice and stored file. |
| `POST` | `/api/invoices/export` | Exports selected invoice IDs belonging to the current user. |
| `GET` | `/api/invoices/export/xlsx` or `/api/invoices/export/csv` | Exports the current user's filtered invoice set. |
| `GET` | `/uploads/{filename}` | Serves a file only after verifying ownership of its invoice. |

The invoice API is also available under the compatibility prefix `/api/v1/documents`. Invoice and file endpoints require a valid session.

---

## 6. Recommended Folder Structure

```text
invoice-extractor/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app entry point & CORS config
│   │   ├── config.py               # Environment variables (API keys, DB URL)
│   │   ├── database.py             # DB engine & session setup
│   │   ├── models.py               # SQLModel / SQLAlchemy tables
│   │   ├── schemas.py              # Pydantic request/response & AI extraction schemas
│   │   ├── security.py             # Password hashing and signed session tokens
│   │   ├── auth_dependencies.py    # Resolve current account from session cookie
│   │   ├── routers/
│   │   │   ├── auth.py             # Sign-up, sign-in, sign-out, and current user
│   │   │   ├── files.py            # Authenticated uploaded-file access
│   │   │   └── invoices.py        # Owner-scoped upload, CRUD, and export routes
│   │   └── services/
│   │       ├── ai_extractor.py     # Multimodal LLM API integration
│   │       ├── validator.py        # Math, duplicate, and field validation rules
│   │       └── excel_exporter.py   # pandas + openpyxl workbook generator
│   ├── uploads/                    # Local file storage (gitignored)
│   ├── requirements.txt
│   └── .env
└── frontend/
    ├── src/
    │   ├── api/
    │   │   └── client.ts           # Typed API wrapper with cookie credentials
    │   ├── components/
    │   │   ├── AuthScreen.tsx      # Sign-in and sign-up
    │   │   ├── FileUploadZone.tsx  # Drag & drop batch uploader
    │   │   ├── DocumentTable.tsx   # Main dashboard table + bulk export
    │   │   └── ReviewModal.tsx     # Side-by-side image viewer & edit form
    │   ├── types/
    │   │   └── document.ts         # TypeScript interfaces
    │   ├── App.tsx
    │   └── main.tsx
    ├── package.json
    └── tailwind.config.js
```

---

## 7. Step-by-Step Development Roadmap (For AI Code Generation)

### Step 1: Backend Foundation & Database Setup
1. Initialize Python virtual environment and install dependencies:
   `fastapi uvicorn sqlalchemy psycopg2-binary pydantic python-multipart pandas openpyxl pillow pymupdf google-genai` (or `openai`).
2. Configure `.env` with `DATABASE_URL`, `GEMINI_API_KEY`, and a unique `AUTH_SECRET_KEY` of at least 32 characters.
3. Implement `models.py` and `database.py` to auto-create `documents` and `line_items` tables on startup.

### Step 2: AI Extraction Service (`ai_extractor.py`)
1. Write a function `extract_invoice_data(file_path: str, mime_type: str) -> InvoiceExtractionSchema`.
2. If `mime_type == "application/pdf"`, convert pages to images using `PyMuPDF` (`fitz`) or pass the PDF directly if supported by the chosen multimodal API.
3. Send the document with a strict system prompt instructing the model to extract exact numbers, standardize dates to `YYYY-MM-DD`, and return structured JSON matching `InvoiceExtractionSchema`.

### Step 3: Validation Engine (`validator.py`)
1. Implement `validate_extraction(data: InvoiceExtractionSchema, db: Session) -> list[str]`.
2. Return a list of human-readable warnings if math checks fail, required fields are missing, or a duplicate invoice is detected.
3. Set document status to `NEEDS_REVIEW` if warnings exist, otherwise `VERIFIED`.

### Step 4: Pandas & OpenPyXL Export Service (`excel_exporter.py`)
1. Query selected `documents` and their `line_items` from the database.
2. Build two `pandas.DataFrame` objects: `df_summary` and `df_items`.
3. Write both DataFrames to an `io.BytesIO()` buffer using `pd.ExcelWriter(..., engine='openpyxl')`.
4. Access the `openpyxl` worksheet objects to style headers (bold, fill color), format currency columns, auto-fit column widths, and append a `SUM` row at the bottom.
5. Return the buffer as a FastAPI `StreamingResponse` with header `Content-Disposition: attachment; filename="invoices_export.xlsx"`.

### Step 5: FastAPI Endpoints (`routers/documents.py`)
1. Build upload endpoint using FastAPI `BackgroundTasks` so uploaded files process asynchronously without blocking the HTTP response.
2. Build `GET`, `PUT`, `DELETE`, and `POST /export` endpoints.
3. Serve `/uploads/{filename}` through an authenticated endpoint that verifies ownership before returning the document.

### Step 6: React Frontend Implementation
1. Scaffold Vite + React + TypeScript + Tailwind CSS project.
2. Build `FileUploadZone.tsx` supporting multi-file drag-and-drop with upload progress.
3. Build `DocumentTable.tsx` with auto-polling (every 3 seconds while any document is `PENDING` or `PROCESSING`), status badges (`Needs Review`, `Verified`), checkboxes, and an **"Export Selected to Excel"** button.
4. Build `ReviewModal.tsx` with a side-by-side layout: image/PDF preview on the left, editable inputs + add/remove line items on the right, and a **"Save & Verify"** action.

### Step 7: Testing & Edge-Case Hardening
1. Test with 15+ varied samples: crumpled thermal receipts, multi-page PDF invoices, handwritten totals, and non-English/bilingual bills.
2. Handle API rate limits and timeouts gracefully (mark document `FAILED` with an error message and a **"Retry"** button).

## 8. Current Implementation Notes

The current app includes account sign-up, sign-in, sign-out, and session lookup at `/api/auth/signup`, `/api/auth/login`, `/api/auth/logout`, and `/api/auth/me`. Sessions use a signed JWT in a seven-day HttpOnly, SameSite=Lax cookie. Passwords are hashed with Argon2 using `pwdlib`; sign-up requires at least 12 characters. Configure `AUTH_SECRET_KEY` locally with a unique random value of at least 32 characters. Enable `AUTH_COOKIE_SECURE=true` when deploying behind HTTPS.

Invoice rows have an `owner_id`; all invoice reads and writes, duplicate checks, export queries, and document previews are owner-scoped. The first user created against an existing database claims rows with no owner to retain local legacy data. Uploaded files are not publicly mounted. The invoice routes are available at `/api/invoices` and have a compatibility alias at `/api/v1/documents`.

The React sign-up/sign-in screen, dashboard, invoice table, upload area, and review drawer include responsive layouts. The current authentication view was browser-checked at 320px, 390px, and 1440px with no horizontal overflow. Email verification, password reset, billing, and commercial account recovery remain out of scope and must be added before treating the MVP as a fully launched SaaS product.

## 9. Categorization, Warnings, and Receipt Questions

- Gemini extraction suggests a category based on the vendor and line-item descriptions. A suggestion is not a user-confirmed category. **Save & Verify** confirms the category and stores a vendor preference scoped to that user for future extractions. Existing categories are treated as unconfirmed until reviewed.
- The review drawer shows warnings for duplicates, arithmetic mismatches, and unusual totals. Amounts are compared with the median of at least three earlier invoices from the same user, vendor, and currency. An amount outside half to double that median is a warning, not proof of fraud or error.
- `POST /api/assistant/ask` uses a local Ollama model to translate English or Roman Urdu questions and up to six prior questions into a restricted plan. It cannot issue SQL or choose the account; calculations read the authenticated user's current invoices and line items. Business operations support product amount and confirmed-quantity rankings, two-period comparisons, monthly totals and purchase-vendor lists. Invoice-level operations remain available. Outputs disclose filters, periods, currency, metric, exclusions and matching references. AI interpretations can be wrong and should be checked. `OLLAMA_MODEL` defaults to `qwen2.5:7b`; conversion and general-purpose chat are not implemented.
- Startup adds `invoices.document_type` with `unknown` as the legacy and new-record default, and line-item product group, unit and quantity-confirmation fields. Users classify sales, purchases and their returns, and manually group product variants and confirm quantities and units in the review drawer. Unknown types and unconfirmed quantities are excluded from the respective analytics. Amounts use stored line totals without allocating invoice-level tax or discounts; return types subtract absolute recorded values. Different currencies and units stay separate. Back up the database before upgrading.