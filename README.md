# Automated Invoice & Receipt Extractor

A local-first invoice and receipt review app. FastAPI stores documents and extracted fields in SQLite (or PostgreSQL), Google Gemini extracts structured data, and the React dashboard supports human review plus Excel/CSV exports.

## Requirements

- Python 3.11+ (Python 3.15.2 validated on Windows)
- Node.js 20+
- A Google Gemini API key for live extraction
- A unique authentication signing key (`AUTH_SECRET_KEY`)

## Backend

From the repository root, create and activate a virtual environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` and replace `AUTH_SECRET_KEY` in `.env` with a unique random value of at least 32 characters. Generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

For a deployed HTTPS site, set `AUTH_COOKIE_SECURE=true`. Authentication uses an HttpOnly, SameSite=Lax session cookie with a seven-day expiry and Argon2 password hashes. Sign-up requires a 12-character minimum password. Invoice queries, exports, and uploaded-file previews are restricted to the signed-in user. On an existing database, the first account created claims previously unowned invoices; subsequent accounts cannot access those records. Extraction currently uses the Gemini Interactions API with `gemini-3.6-flash` and requires `google-genai` 2.0 or newer. The model default can be changed in `backend/app/services/extractor.py`. `DATABASE_URL` defaults to a local SQLite database. For PostgreSQL use a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost:5432/invoices` and install `psycopg[binary]` if needed.

Start the API:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The API and interactive docs are available at `http://localhost:8000` and `http://localhost:8000/docs`.

## Frontend

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` or `http://127.0.0.1:5173`. The frontend connects to the API on the same host at port 8000 by default; set `VITE_API_URL` in `frontend\.env.local` only when the API is hosted elsewhere.

## Workflow

Upload up to 20 JPG, PNG, WEBP, or PDF files (10 MB each). Each is saved and processed asynchronously. Gemini requests retry transient overload/server errors with short backoffs and have a 90-second total time limit. Extraction failures are marked `failed` with a visible explanation and can be retried from the review panel. If the backend stops while uploads are pending or processing, they are marked failed on the next startup so they can be retried. Open a document to review, verify, or permanently delete it and its uploaded file. Validation warnings and duplicate matches are retained with the invoice. Export selected or filtered invoices as an `.xlsx` workbook (summary and line-item sheets) or CSV.

On phones and tablets, invoices appear as cards and the review drawer stacks the original document above the editable fields. Scroll within the drawer to reach all fields; its action buttons remain visible.

Uploaded files at `/uploads/{stored-filename}` require the same authenticated session as the API. Configure HTTPS, a strong signing key, backups, and production monitoring before deploying the service publicly. Email verification, password reset, and billing are not included.

### Smart categories and warnings

The existing Gemini extraction suggests a category from the vendor and line-item descriptions. Suggestions are marked unconfirmed even when the invoice has automatically passed validation. In the review drawer, edit the category if necessary and choose **Save & Verify** to confirm it; the chosen category becomes your private preference for future documents from that vendor. Existing categories remain unconfirmed until reviewed. The database migration runs when the API starts; back up the database before upgrading.

The review drawer also shows potential duplicates and arithmetic discrepancies. Unusual amounts are flagged only when at least three earlier invoices for the same vendor, account, and currency are available: a total outside half to double the median is highlighted. These are warnings, not proof of mistakes. They are calculated from the saved invoice, so save edits and reopen the review to update the comparisons.

### Ask Your Business

The chat panel uses a **local Ollama model** to interpret questions and follow-ups in English or Roman Urdu, for example:

- `Which product generated the most sales revenue this year?`
- `Which product sold the most units this year compared with last year?`
- `2024 aur 2025 mein product sales ka comparison karo`
- `Which product did I spend the most money on this year?`
- `Show monthly sales of product Coffee` or `Which vendors did I buy Coffee from?`

**Before upgrading, stop the backend and back up your database.** Startup adds the business fields to existing databases. All existing and new documents start as `Unknown` until you choose Sale, Purchase, Sale return, or Purchase return in the review drawer and save. Unknown documents are excluded from business analytics and reported. The app does not infer a sale from a receipt.

Review each line item's original description and, when needed, enter the same **Product group** for variants you know are the same product. Without a group, the original description is used. Only case and whitespace are automatically normalized; uncertain matches are not silently merged. Corrections are made per line item, so update each variant that should be grouped. To use quantities, enter a unit and explicitly check the quantity and unit on each relevant line item. Existing quantities cannot be assumed correct because earlier extraction could default them to 1; they start unconfirmed.

To enable it on Windows:

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and start the Ollama application.
2. Open a new PowerShell terminal and download the local model (several GB; allow time for the download):

   ```powershell
   ollama pull qwen2.5:7b
   ```

3. Keep Ollama running, start the backend and frontend as described above, and try a question. If Ollama is not running, start the application or run `ollama serve` in a separate terminal. If the service is already running, do not start a second copy.

The backend defaults to `OLLAMA_MODEL=qwen2.5:7b`; set this in the root `.env` and restart the backend to use another **installed local** Ollama model. Smaller models may need less memory, but can interpret questions less accurately. Model startup and responses can be slow, especially without a GPU. The local endpoint is fixed at `127.0.0.1:11434`, with a 90-second HTTP timeout. Missing models, service errors, and invalid responses are reported in the panel.

The model receives your question and up to six earlier questions, not invoice records; do not select an Ollama cloud model or configure Ollama to forward requests if questions must stay local. It translates questions into a validated, restricted query plan; it cannot execute SQL or select the user. The backend reads the authenticated user's current invoice and line-item records directly and calculates results with decimal arithmetic. Uploads, edits and deletes are reflected in the next question without a separate index. Review the displayed filters: the model can misinterpret questions and cannot reliably answer every request.

Business analytics support line-item amounts or confirmed quantities grouped by product, month or vendor, plus two-period comparisons and supplier lists. Product filters match the reviewed group or original description exactly after case and whitespace normalization. Use ISO dates such as `2025-01-01` for custom date ranges; calendar years use the API server's UTC date, and “this year” ends today. Comparisons display both ranges; a year-to-date period can therefore be shorter than a full previous year. Invoice-level lists and totals remain available; their line-item filter selects whole invoices rather than item totals.

Amounts use recorded line totals. Invoice-level tax and discounts are **not allocated** to products, and line totals may already include adjustments. Return types subtract the absolute recorded line total or quantity; returns not marked as such cannot be reliably identified. Missing line totals are excluded, not estimated. Quantities with missing or unconfirmed units are excluded, and different unit names are never combined. Amounts are separated by currency with no conversion. Results exclude failed and still-processing documents, report missing dates and line items where applicable, and may include unconfirmed categories. The panel provides up to 50 matching references with links to review invoices. Unsupported comparisons, currency conversion, arbitrary SQL and edits are not supported. Conversation history stays in the browser until sign-out or refresh.

**General chat and caching.** The assistant also answers non-data questions (what the system is, how to use it, other topics) with the local model, which is given a description of the app and a count-only summary of your document statuses and types, never invoice contents. Answers are cached in server memory per user: a repeated question, or a differently worded one that resolves to the same query plan, is returned instantly marked "Instant answer". The cache is cleared on every upload, extraction, edit, retry and delete, and on backend restart. Different wordings still need one model call to be interpreted. On CPU-only machines a 7B model can take 15–30 seconds to interpret a question and a couple of minutes for a long general reply; set `OLLAMA_TIMEOUT_SECONDS` (default 240) or choose a smaller installed model with `OLLAMA_MODEL` for speed at lower accuracy.

Category extraction still uses the existing `GEMINI_API_KEY` and model configuration; Gemini unavailability is surfaced as an extraction failure through the existing retry workflow.

## Validation

Backend tests:

```powershell
cd backend
python -m pytest
```

Frontend production build:

```powershell
cd frontend
npm run build
```
