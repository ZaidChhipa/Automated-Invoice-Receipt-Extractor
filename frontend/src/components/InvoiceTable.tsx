import { ArrowDownToLine, ChevronRight, FileText, Search, SlidersHorizontal } from "lucide-react";
import type { Invoice, InvoiceStatus } from "../types/invoice";

interface InvoiceTableProps {
  invoices: Invoice[];
  selected: Set<string>;
  onSelect: (id: string, checked: boolean) => void;
  onSelectAll: (checked: boolean) => void;
  onOpen: (invoice: Invoice) => void;
  search: string;
  onSearch: (value: string) => void;
  status: string;
  onStatus: (value: string) => void;
  startDate: string;
  endDate: string;
  onStartDate: (value: string) => void;
  onEndDate: (value: string) => void;
  onExport: (format: "xlsx" | "csv", selectedOnly: boolean) => void;
  exporting: boolean;
}

const statusNames: Record<InvoiceStatus, string> = {
  pending: "Queued",
  processing: "Extracting",
  verified: "Verified",
  needs_review: "Needs review",
  failed: "Failed",
};

function money(value: Invoice["total_amount"], currency: string): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(`${value}T00:00:00`);
  return Number.isNaN(parsed.valueOf()) ? "—" : new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(parsed);
}

export function InvoiceTable({
  invoices, selected, onSelect, onSelectAll, onOpen, search, onSearch,
  status, onStatus, startDate, endDate, onStartDate, onEndDate, onExport, exporting,
}: InvoiceTableProps) {
  const allSelected = invoices.length > 0 && invoices.every((invoice) => selected.has(invoice.id));
  return (
    <section className="table-card">
      <div className="table-heading">
        <div>
          <h2>All documents <span className="count-pill">{invoices.length}</span></h2>
          <p>Review and manage your extracted invoices</p>
        </div>
        <div className="export-actions">
          <button className="button button-outline" disabled={exporting || invoices.length === 0} onClick={() => onExport("csv", false)}>
            <ArrowDownToLine size={15} /> Export CSV
          </button>
          <button className="button button-primary" disabled={exporting || invoices.length === 0} onClick={() => onExport("xlsx", false)}>
            <ArrowDownToLine size={15} /> Export Excel
          </button>
        </div>
      </div>
      <div className="table-filters">
        <label className="search-field">
          <Search size={16} />
          <input value={search} onChange={(event) => onSearch(event.target.value)} placeholder="Search vendor or invoice number" />
        </label>
        <label className="filter-field">
          <SlidersHorizontal size={15} />
          <select value={status} onChange={(event) => onStatus(event.target.value)} aria-label="Filter by status">
            <option value="">All statuses</option>
            <option value="verified">Verified</option>
            <option value="needs_review">Needs review</option>
            <option value="failed">Failed</option>
            <option value="processing">Processing</option>
            <option value="pending">Queued</option>
          </select>
        </label>
        <div className="date-filters">
          <input type="date" aria-label="Start date" value={startDate} onChange={(event) => onStartDate(event.target.value)} />
          <span>to</span>
          <input type="date" aria-label="End date" value={endDate} onChange={(event) => onEndDate(event.target.value)} />
        </div>
      </div>
      {selected.size > 0 && (
        <div className="selection-bar">
          <span>{selected.size} selected</span>
          <div>
            <button className="text-button" disabled={exporting} onClick={() => onExport("csv", true)}>Export CSV</button>
            <button className="text-button" disabled={exporting} onClick={() => onExport("xlsx", true)}>Export Excel</button>
          </div>
        </div>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th className="checkbox-cell"><label><input type="checkbox" checked={allSelected} onChange={(event) => onSelectAll(event.target.checked)} aria-label="Select all invoices" /><span className="select-all-label">Select all</span></label></th>
              <th>Vendor / document</th>
              <th>Invoice date</th>
              <th>Invoice #</th>
              <th>Category</th>
              <th>Total</th>
              <th>Status</th>
              <th><span className="sr-only">Open</span></th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((invoice) => (
              <tr key={invoice.id} onClick={() => onOpen(invoice)}>
                <td className="checkbox-cell" onClick={(event) => event.stopPropagation()}>
                  <input type="checkbox" checked={selected.has(invoice.id)} onChange={(event) => onSelect(invoice.id, event.target.checked)} aria-label={`Select ${invoice.file_name}`} />
                </td>
                <td>
                  <div className="vendor-cell">
                    <span className="document-icon"><FileText size={16} /></span>
                    <span><strong>{invoice.vendor_name || invoice.file_name}</strong><small>{invoice.file_name}</small></span>
                  </div>
                </td>
                <td data-label="Invoice date">{formatDate(invoice.invoice_date)}</td>
                <td data-label="Invoice #" className="muted-cell">{invoice.invoice_number || "—"}</td>
                <td data-label="Category"><span className="category-chip">{invoice.category || "Other"}</span></td>
                <td data-label="Total" className="amount-cell">{money(invoice.total_amount, invoice.currency)}</td>
                <td data-label="Status"><span className={`status-badge status-${invoice.status}`}><i />{statusNames[invoice.status]}</span></td>
                <td><button type="button" className="icon-button" aria-label={`Review ${invoice.file_name}`} onClick={(event) => { event.stopPropagation(); onOpen(invoice); }}><ChevronRight size={17} className="row-chevron" /></button></td>
              </tr>
            ))}
          </tbody>
        </table>
        {invoices.length === 0 && (
          <div className="empty-table">
            <div className="empty-icon"><FileText size={22} /></div>
            <strong>No invoices found</strong>
            <span>Upload a document or adjust your filters to see results.</span>
          </div>
        )}
      </div>
    </section>
  );
}
