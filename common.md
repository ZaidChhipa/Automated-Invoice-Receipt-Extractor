# AI Architecture & Decision Reference Log

> Living record of AI components, implementation choices, development assistance, and verification status. Update this document when the model, SDK, prompts, schemas, or AI-assisted workflows change.

## Quick reference

| Component | Choice | Purpose | Stage / location |
|---|---|---|---|
| Extraction model | Google Gemini `gemini-3.6-flash` | Extract invoice and receipt fields from image or PDF uploads | Runtime extraction: [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) |
| Gemini API | Interactions API | Send multimodal document input and receive structured output | Runtime extraction: `client.interactions.create()` in [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) |
| Gemini SDK | `google-genai` 3.6.1 (`>=2.0,<4.0`) | Call Gemini from the Python backend using the current Interactions schema | Runtime extraction; dependency: [`backend/requirements.txt`](./backend/requirements.txt) |
| Structured output | Interactions API JSON response format built from Pydantic JSON Schema | Constrain model output to the invoice extraction shape | Runtime extraction: [`backend/app/services/extractor.py`](./backend/app/services/extractor.py), [`backend/app/schemas.py`](./backend/app/schemas.py) |
| Extraction timeout | SDK whole-call timeout of 90 seconds | Prevent uploads from remaining in processing indefinitely when a Gemini request hangs | [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) |
| Transient API retry | Up to 4 attempts with bounded exponential backoff for HTTP 429/5xx | Recover from temporary Gemini service overload without retrying permanent client errors | [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) |
| Schema validation | Pydantic v2 | Define and validate extracted fields and API payloads | Backend contracts: [`backend/app/schemas.py`](./backend/app/schemas.py) |
| Deterministic validation | Python and SQLAlchemy | Check totals, required fields, line-item sums, and possible duplicates | Backend validation: [`backend/app/services/validator.py`](./backend/app/services/validator.py) |
| AI coding assistant | Copilot SDK in VS Code | Assist with implementation, code review, and development checks | Development workflow; specific underlying model was not exposed |
| Development skills | `typescript-setup`, `python-fact-grounded-coding` | Guide frontend setup and evidence-based Python changes | Development setup and verification |
| Authentication implementation | Copilot-assisted React and FastAPI changes | Add account sign-up/sign-in and user-specific invoice handling | [`frontend/src/components/AuthScreen.tsx`](./frontend/src/components/AuthScreen.tsx), [`backend/app/routers/auth.py`](./backend/app/routers/auth.py) |
| Category suggestion | Existing Gemini structured extraction plus user-specific corrections | Suggest categories from document content and retain a user's confirmed vendor preference | [`backend/app/services/extractor.py`](./backend/app/services/extractor.py), [`backend/app/services/categorization.py`](./backend/app/services/categorization.py) |
| Business questions and anomalies | Local Ollama structured query planning; deterministic execution | Interpret questions locally; enforce owner-scoped product analytics and decimal calculations | [`backend/app/services/receipt_planner.py`](./backend/app/services/receipt_planner.py), [`backend/app/services/business_questions.py`](./backend/app/services/business_questions.py), [`backend/app/services/insights.py`](./backend/app/services/insights.py) |

## 1. Runtime document extraction

### What AI tool, model, SDK, or library was used?

- **Model:** Google Gemini `gemini-3.6-flash` (current default; editable in `backend/app/services/extractor.py`).
- **API:** Gemini Interactions API.
- **SDK:** Google’s `google-genai` Python SDK, constrained to `>=2.0,<4.0`; version 3.6.1 was installed and tested. Version 2.0 or newer is required for the current Interactions API schema.
- **Structured output:** The request uses `response_format` with `mime_type="application/json"` and `InvoiceExtraction.model_json_schema()`.
- **Schema library:** Pydantic v2 defines `InvoiceExtraction` and `ExtractedLineItem`.
- **Data retention:** Requests set `store=False`.
- **Timeout:** Each extraction request has a 90-second whole-call timeout.
- **Retries:** HTTP 429 and 5xx API errors are retried up to four total attempts with 2-, 5-, and 10-second backoffs, within the same 90-second time budget. Other API errors fail immediately.

### Why was it chosen, and what alternatives were available?

The original implementation called `gemini-2.5-flash` through `generate_content`. A live upload returned a `404 NOT_FOUND`: Google reported that the model was no longer available to new users and recommended a newer model and the Interactions API. The extractor was migrated to the Interactions API and `gemini-3.8-flash`; after the user reported provider overload, the configured model was changed to `gemini-3.6-flash`.

Gemini provides multimodal input for uploaded document images and PDFs. Structured output lets the backend request data conforming to a defined Pydantic schema instead of relying on free-form model responses. The request uses `store=False` to avoid retaining invoice content as server-side interaction state.

Alternatives considered in the project specification include:

- **OpenAI vision-capable models**, such as GPT-4o-mini or GPT-5-mini: possible multimodal extraction alternatives, but not implemented.
- **Anthropic Claude Haiku or Sonnet:** another possible model API, but not implemented.
- **AWS Textract or Azure Document Intelligence:** managed document extraction services; not selected for this implementation.
- **Tesseract OCR plus regular expressions:** a local OCR-based approach, but it would require additional logic to interpret varied invoice layouts and calculate structured fields.

These alternatives are documented as options, not as integrations in the current code.

### At which stage and where was it used?

- **Backend extraction pipeline:** [`backend/app/services/extractor.py`](./backend/app/services/extractor.py)  
  `extract_invoice_data(file_path, mime_type)` checks for the configured API key, encodes the uploaded image/PDF as inline base64 content, calls the Gemini Interactions API with `gemini-3.6-flash`, and validates the returned JSON against `InvoiceExtraction`.
- **Extraction schema:** [`backend/app/schemas.py`](./backend/app/schemas.py)  
  `InvoiceExtraction` defines vendor, invoice, totals, dates, and line items. Pydantic also validates model responses.
- **Dependency declaration:** [`backend/requirements.txt`](./backend/requirements.txt)  
  Declares `google-genai` and Pydantic v2 dependency ranges.
- **Configuration:** [`backend/app/config.py`](./backend/app/config.py) and [`.env.example`](./.env.example)  
  Read `GEMINI_API_KEY` from the local environment.
- **Document processing:** [`backend/app/routers/invoices.py`](./backend/app/routers/invoices.py)  
  `process_invoice()` calls the extraction service and records the result and validation status.

Images use Interactions input type `image`; PDFs use `document`. Both are sent inline with their MIME types. This implementation does not add a separate OCR stage or convert PDFs into page images itself.

## 2. Deterministic validation and exports

### What AI tool, model, SDK, or library was used?

No AI model is used for validation or export. These steps use regular Python logic, SQLAlchemy, pandas, and openpyxl.

### Why was this approach chosen, and what alternatives were available?

Financial checks such as total arithmetic, required fields, and duplicate matches need to be explicit and repeatable. They are therefore implemented as deterministic rules rather than delegated to an LLM. pandas and openpyxl produce the requested tabular CSV and formatted Excel output.

### At which stage and where was it used?

- **Validation:** [`backend/app/services/validator.py`](./backend/app/services/validator.py)  
  `validate_extraction()` checks missing critical fields, subtotal/tax/discount arithmetic, line-item sums, and possible duplicates.
- **Excel/CSV export:** [`backend/app/services/exporter.py`](./backend/app/services/exporter.py)  
  `export_xlsx()` and `export_csv()` generate exports. The Excel workbook contains `Invoices_Summary` and `Line_Items_Detail` sheets.
- **Export dependencies:** [`backend/requirements.txt`](./backend/requirements.txt)  
  Declares pandas and openpyxl.

## 3. AI-assisted development workflow

### What AI tool, model, SDK, or library was used?

- **Coding assistant:** An AI assistant using Copilot SDK in VS Code.
- **Underlying coding model:** Not identified in the session information available for this log; no model name should be inferred.
- **Development skills:** The `typescript-setup` skill guided Vite/TypeScript setup. The `python-fact-grounded-coding` skill was used for fact-based dependency and Gemini API changes.

### Why was it chosen, and what alternatives were available?

The assistant was used to interpret the supplied specification, create the application implementation, and help check the frontend build and rendered dashboard. Other coding assistants or manual implementation were possible; none are recorded as having been used for this work.

### At which stage and where was it used?

- **Architecture and implementation:** The assistant used the supplied specification [`automated_invoice_receipt_extractor_specification.md`](./automated_invoice_receipt_extractor_specification.md) to guide changes across the backend and frontend.
- **Frontend setup:** The `typescript-setup` skill informed the TypeScript/Vite setup in [`frontend/tsconfig.json`](./frontend/tsconfig.json) and [`frontend/package.json`](./frontend/package.json).
- **Python 3.15 support:** [`backend/requirements.txt`](./backend/requirements.txt) allows pandas 3.1.1+ because the prior `<3.0` pin selected a pandas source distribution without a compatible Python 3.15 wheel.
- **Gemini migration:** [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) now uses the model and API recommended by the 404 error.
- **Processing recovery:** [`backend/app/services/processing.py`](./backend/app/services/processing.py) and the FastAPI lifespan handler mark in-process uploads failed on startup if a server restart interrupted them; the review UI can retry failed documents.
- **Temporary overload handling:** [`backend/app/services/extractor.py`](./backend/app/services/extractor.py) retries transient 429/5xx Gemini errors with bounded backoff and an overall timeout.
- **Account sign-up and responsive UI:** The Copilot SDK assistant was also used to implement account screens and user-specific document access in [`frontend/src/components/AuthScreen.tsx`](./frontend/src/components/AuthScreen.tsx), [`frontend/src/App.tsx`](./frontend/src/App.tsx), and the backend auth/ownership routes. This is AI-assisted development, not an AI runtime feature.
- **Smart category and receipt insights:** Gemini suggests categories; deterministic code stores per-user preferences and calculates warnings. Receipt questions now use the local Ollama model for structured query planning, while owner scoping and arithmetic remain deterministic.
- **Verification:** The backend suite and frontend TypeScript/Vite build cover the current changes; see the task report for the latest run. Earlier browser viewport checks at 320px, 390px, and 1440px found no horizontal overflow on the sign-up screen. Mocked extractor tests verify image and PDF request payloads and schema parsing. A live Gemini extraction was not run as part of these checks.

## 4. Runtime configuration and operational notes

- Set `GEMINI_API_KEY` in the local `.env` file before expecting uploads to be extracted.
- Without the key, processing fails with a configuration error and the invoice is marked failed.
- The model name is configured in [`backend/app/services/extractor.py`](./backend/app/services/extractor.py); the extraction schema is in [`backend/app/schemas.py`](./backend/app/schemas.py).
- For receipt questions, install and start Ollama and pull `qwen2.5:7b`, or configure `OLLAMA_MODEL` for a different locally installed model. The fixed loopback endpoint receives the question and recent questions, not invoice data. Ollama cloud models or forwarding would change that privacy assumption. Local model responses may be incorrect; review the displayed plan filters. The model cannot execute SQL or determine the user. See the README for supported queries and limitations.
- Business analytics read current invoices and line items directly; no separate search index is used. Historical document types and quantity confirmations default to unknown/unconfirmed. Product grouping is manually correctable per line, and only case and whitespace are automatically normalized. The backend separates currencies and units, uses recorded line totals without allocating header-level taxes or discounts, and subtracts explicitly marked returns.
- No OCR provider or AI-based validation service is configured in this project.
- Uploaded invoice content is sent to Google's Gemini service. Requests use `store=False`.

## 5. Account security and data ownership (non-AI components)

Authentication uses signed JWTs in HttpOnly, SameSite=Lax cookies (`backend/app/security.py` and `backend/app/routers/auth.py`). Passwords are stored as Argon2 hashes using `pwdlib`; `PyJWT` signs seven-day sessions. SQLAlchemy associates invoices with `owner_id`, and invoice queries, updates, deletes, exports, duplicate checks, and uploaded-file previews are filtered by the authenticated user. Uploaded files are served through an authenticated route instead of a public static directory.

The first account created on an existing database claims rows with no owner to preserve the local user's previous invoices. New accounts do not gain access to those records. Production deployments must configure a unique `AUTH_SECRET_KEY` and enable `AUTH_COOKIE_SECURE` behind HTTPS. Email verification, password reset, and billing are not included.

## 6. Reusable entry template

For each future AI component, record:

### Component name

**What AI tool, model, SDK, or library was used?**
- Exact model/API/SDK and version or dependency range:
- Structured output, schema, or other relevant configuration:

**Why was it chosen, and what alternatives were available?**
- Purpose and technical reasoning:
- Alternatives considered and why they were not selected:

**At which stage and where in the project was it used?**
- Development/runtime stage:
- Exact file paths, functions, and relevant configuration:
- Verification performed and any limitations: