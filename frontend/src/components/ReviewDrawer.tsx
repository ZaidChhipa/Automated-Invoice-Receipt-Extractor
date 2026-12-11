import { useEffect, useState } from "react";
import {
  AlertCircle, Check, ChevronDown, ChevronUp, ExternalLink, FileText, LoaderCircle,
  Minus, Plus, RotateCw, Trash2, X, ZoomIn, ZoomOut,
} from "lucide-react";
import { deleteInvoice, getInvoice, getInvoiceInsights, previewUrl, retryInvoice, updateInvoice } from "../api/client";
import type { DocumentType, Invoice, InvoiceInsights, InvoiceUpdate, LineItem } from "../types/invoice";

interface ReviewDrawerProps {
  invoice: Invoice;
  onClose: () => void;
  onSaved: (invoice: Invoice) => void;
  onDeleted: (id: string) => void;
}

function numberOrNull(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function ReviewDrawer({ invoice: selectedInvoice, onClose, onSaved, onDeleted }: ReviewDrawerProps) {
  const [invoice, setInvoice] = useState<Invoice>(selectedInvoice);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const [insights, setInsights] = useState<InvoiceInsights | null>(null);
  const [insightsError, setInsightsError] = useState("");
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    getInvoice(selectedInvoice.id)
      .then((result) => { if (active) setInvoice(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load invoice."); })
      .finally(() => { if (active) setLoading(false); });
    setInsights(null);
    setInsightsError("");
    getInvoiceInsights(selectedInvoice.id)
      .then((result) => { if (active) setInsights(result); })
      .catch((reason: unknown) => { if (active) setInsightsError(reason instanceof Error ? reason.message : "Could not load warnings."); });
    return () => { active = false; };
  }, [selectedInvoice.id]);

  function setField<K extends keyof Invoice>(key: K, value: Invoice[K]) {
    setInvoice((current) => ({
      ...current, [key]: value,
      ...((key === "category" || key === "vendor_name") && current[key] !== value ? { category_confirmed: false } : {}),
    }));
  }

  function setItem(index: number, patch: Partial<LineItem>) {
    setInvoice((current) => ({
      ...current,
      line_items: current.line_items.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item),
    }));
  }

  function addItem() {
    setInvoice((current) => ({
      ...current,
      line_items: [...current.line_items, { description: "", product_name: null, quantity: 1, unit: null, quantity_confirmed: false, unit_price: null, total_price: null }],
    }));
  }

  function removeItem(index: number) {
    setInvoice((current) => ({
      ...current,
      line_items: current.line_items.filter((_, itemIndex) => itemIndex !== index),
    }));
  }

  async function save(approve: boolean) {
    if (invoice.line_items.some((item) => !item.description.trim())) {
      setError("Enter a description for each line item.");
      return;
    }
    if (invoice.line_items.some((item) => numberOrNull(item.quantity) === null || Number(item.quantity) < 0 || (item.quantity_confirmed && !item.unit?.trim()))) {
      setError("Enter a non-negative quantity for each item and a unit for each confirmed quantity.");
      return;
    }
    setSaving(true);
    setError("");
    const payload: InvoiceUpdate = {
      document_type: invoice.document_type,
      vendor_name: invoice.vendor_name,
      vendor_address: invoice.vendor_address,
      invoice_number: invoice.invoice_number,
      invoice_date: invoice.invoice_date,
      due_date: invoice.due_date,
      currency: invoice.currency,
      subtotal: numberOrNull(invoice.subtotal),
      tax_amount: numberOrNull(invoice.tax_amount),
      discount_amount: numberOrNull(invoice.discount_amount),
      total_amount: numberOrNull(invoice.total_amount),
      payment_method: invoice.payment_method,
      category: invoice.category,
      line_items: invoice.line_items.map((item) => ({
        ...item,
        description: item.description.trim(),
        quantity: item.quantity,
        unit_price: numberOrNull(item.unit_price),
        total_price: numberOrNull(item.total_price),
      })),
      approve,
    };
    try {
      const saved = await updateInvoice(invoice.id, payload);
      onSaved(saved);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save invoice.");
    } finally {
      setSaving(false);
    }
  }

  async function retryExtraction() {
    setSaving(true);
    setError("");
    try {
      const retried = await retryInvoice(invoice.id);
      onSaved(retried);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not retry extraction.");
    } finally {
      setSaving(false);
    }
  }

  async function removeInvoice() {
    const extractionInProgress = invoice.status === "pending" || invoice.status === "processing";
    const warning = extractionInProgress
      ? "\n\nAn extraction already in progress may continue briefly after deletion."
      : "";
    if (!window.confirm(`Permanently delete "${invoice.file_name}" and its extracted data?${warning}`)) return;

    setDeleting(true);
    setError("");
    try {
      await deleteInvoice(invoice.id);
      onDeleted(invoice.id);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete invoice.");
    } finally {
      setDeleting(false);
    }
  }

  const fileUrl = previewUrl(invoice.file_path);
  const isPdf = invoice.mime_type === "application/pdf";

  return (
    <div className="drawer-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="review-drawer" role="dialog" aria-modal="true" aria-labelledby="review-title">
        <header className="drawer-header">
          <div className="drawer-heading">
            <button className="icon-button mobile-close" onClick={onClose} aria-label="Close review"><X size={19} /></button>
            <span className="drawer-file-icon"><FileText size={17} /></span>
            <div><h2 id="review-title">{invoice.vendor_name || invoice.file_name}</h2><p>{invoice.file_name} <span>·</span> {invoice.status.replace("_", " ")}</p></div>
          </div>
          <div className="drawer-actions">
            <a className="icon-button" href={fileUrl} target="_blank" rel="noreferrer" aria-label="Open original file"><ExternalLink size={17} /></a>
            <button className="icon-button desktop-close" onClick={onClose} aria-label="Close review"><X size={19} /></button>
          </div>
        </header>

        <div className="review-content">
          <aside className="preview-pane">
            <div className="pane-topline"><span>Original document</span><span>{invoice.mime_type.split("/")[1]?.toUpperCase()}</span></div>
            <div className={`document-preview ${isPdf ? "pdf-preview" : ""}`}>
              {loading ? <LoaderCircle className="spin preview-loader" size={28} /> : isPdf ? (
                <iframe title={`Preview of ${invoice.file_name}`} src={fileUrl} />
              ) : (
                <img
                  src={fileUrl}
                  alt={`Uploaded document ${invoice.file_name}`}
                  style={{ transform: `scale(${zoom}) rotate(${rotation}deg)` }}
                />
              )}
            </div>
            <div className="preview-controls">
              <span>Preview</span>
              <div>
                <button className="icon-button" onClick={() => setZoom((value) => Math.max(0.6, value - 0.2))} aria-label="Zoom out"><ZoomOut size={16} /></button>
                <span>{Math.round(zoom * 100)}%</span>
                <button className="icon-button" onClick={() => setZoom((value) => Math.min(2, value + 0.2))} aria-label="Zoom in"><ZoomIn size={16} /></button>
                {!isPdf && <button className="icon-button" onClick={() => setRotation((value) => (value + 90) % 360)} aria-label="Rotate image"><RotateCw size={16} /></button>}
              </div>
            </div>
          </aside>

          <div className="editor-pane">
            <div className="editor-title-row">
              <div><span className="eyebrow">VERIFY DETAILS</span><h3>Invoice information</h3></div>
              <span className={`status-badge status-${invoice.status}`}><i />{invoice.status.replace("_", " ")}</span>
            </div>
            {invoice.validation_notes && (
              <div className={`validation-alert ${invoice.status === "failed" ? "validation-error" : ""}`}>
                <AlertCircle size={17} />
                <div><strong>{invoice.status === "failed" ? "Extraction issue" : "Please review these details"}</strong>
                  {invoice.validation_notes.split("\n").map((note) => <span key={note}>{note}</span>)}
                </div>
              </div>
            )}
            {invoice.confidence_notes && <p className="confidence-note">AI note: {invoice.confidence_notes}</p>}
            {insightsError && <div className="inline-error" role="alert">Warnings unavailable: {insightsError}</div>}
            {insights && insights.warnings.length > 0 && (
              <div className="validation-alert" role="status">
                <AlertCircle size={17} />
                <div><strong>Potential issues to review (not proof of an error)</strong>
                  {insights.warnings.map((warning, index) => <span key={`${warning.kind}-${index}`}>{warning.message}</span>)}
                </div>
              </div>
            )}

            <div className="form-section">
              <div className="section-label"><span>Vendor details</span><ChevronDown size={15} /></div>
              <div className="form-grid">
                <label className="form-field full-field"><span>Document type</span>
                  <select value={invoice.document_type} onChange={(event) => setField("document_type", event.target.value as DocumentType)}>
                    <option value="unknown">Unknown — excluded from sales and purchase analytics</option>
                    <option value="sale">Sale</option><option value="purchase">Purchase</option>
                    <option value="sale_return">Sale return / credit note</option><option value="purchase_return">Purchase return / credit note</option>
                  </select>
                </label>
                <label className="form-field full-field"><span>Vendor name</span><input value={invoice.vendor_name ?? ""} onChange={(event) => setField("vendor_name", event.target.value)} placeholder="Business or merchant name" /></label>
                <label className="form-field full-field"><span>Vendor address</span><input value={invoice.vendor_address ?? ""} onChange={(event) => setField("vendor_address", event.target.value)} placeholder="Street address" /></label>
                <label className="form-field"><span>Invoice number</span><input value={invoice.invoice_number ?? ""} onChange={(event) => setField("invoice_number", event.target.value)} placeholder="—" /></label>
                <label className="form-field"><span>Category · {invoice.category_confirmed ? "Confirmed" : "Suggested, not confirmed"}</span><input value={invoice.category ?? ""} onChange={(event) => setField("category", event.target.value)} placeholder="e.g. Office supplies" /></label>
                <label className="form-field"><span>Invoice date</span><input type="date" value={invoice.invoice_date ?? ""} onChange={(event) => setField("invoice_date", event.target.value || null)} /></label>
                <label className="form-field"><span>Due date</span><input type="date" value={invoice.due_date ?? ""} onChange={(event) => setField("due_date", event.target.value || null)} /></label>
                <label className="form-field"><span>Payment method</span><input value={invoice.payment_method ?? ""} onChange={(event) => setField("payment_method", event.target.value)} placeholder="—" /></label>
                <label className="form-field"><span>Currency</span><input value={invoice.currency} onChange={(event) => setField("currency", event.target.value.toUpperCase())} maxLength={10} /></label>
              </div>
              <p className="confidence-note">Save &amp; Verify confirms this category and remembers it for this vendor in your account.</p>
            </div>

            <div className="form-section">
              <div className="section-label"><span>Line items <span className="item-count">{invoice.line_items.length}</span></span><ChevronUp size={15} /></div>
              {invoice.line_items.length > 0 && (
                <div className="line-items-header"><span>Description</span><span>Qty</span><span>Unit price</span><span>Total</span><span /></div>
              )}
              <div className="line-items-list">
                {invoice.line_items.map((item, index) => (
                  <div className="line-item-row" key={item.id ?? `new-${index}`}>
                    <label className="line-item-field item-description"><span>Description</span><input value={item.description} onChange={(event) => setItem(index, { description: event.target.value, product_name: null })} placeholder="Item description" aria-label="Item description" /></label>
                    <label className="line-item-field"><span>Qty</span><input type="number" min="0" step="any" value={item.quantity} onChange={(event) => setItem(index, { quantity: event.target.value, quantity_confirmed: false })} aria-label="Quantity" /></label>
                    <label className="line-item-field"><span>Unit price</span><input type="number" step="0.01" value={item.unit_price ?? ""} onChange={(event) => setItem(index, { unit_price: event.target.value })} placeholder="0.00" aria-label="Unit price" /></label>
                    <label className="line-item-field"><span>Total</span><input type="number" step="0.01" value={item.total_price ?? ""} onChange={(event) => setItem(index, { total_price: event.target.value })} placeholder="0.00" aria-label="Line total" /></label>
                    <button type="button" className="icon-button remove-item" onClick={() => removeItem(index)} aria-label="Remove item"><Minus size={15} /></button>
                    <div className="line-item-meta">
                      <label className="form-field"><span>Product group (optional)</span><input value={item.product_name ?? ""} onChange={(event) => setItem(index, { product_name: event.target.value || null })} placeholder="Use the same name to group items" /></label>
                      <label className="form-field"><span>Unit</span><input value={item.unit ?? ""} onChange={(event) => setItem(index, { unit: event.target.value || null, quantity_confirmed: false })} placeholder="e.g. pieces or kg" /></label>
                      <label className="quantity-confirm"><input type="checkbox" checked={item.quantity_confirmed} disabled={!item.unit?.trim() || numberOrNull(item.quantity) === null} onChange={(event) => setItem(index, { quantity_confirmed: event.target.checked })} /> I checked this quantity and unit</label>
                    </div>
                  </div>
                ))}
              </div>
              <p className="confidence-note">Items with the same product group are combined. Confirm each quantity and unit before unit comparisons.</p>
              <button className="add-item-button" onClick={addItem}><Plus size={15} /> Add line item</button>
            </div>

            <div className="form-section">
              <div className="section-label"><span>Totals</span><ChevronDown size={15} /></div>
              <div className="form-grid">
                <label className="form-field"><span>Subtotal</span><input type="number" step="0.01" value={invoice.subtotal ?? ""} onChange={(event) => setField("subtotal", event.target.value)} placeholder="0.00" /></label>
                <label className="form-field"><span>Tax</span><input type="number" step="0.01" value={invoice.tax_amount ?? ""} onChange={(event) => setField("tax_amount", event.target.value)} placeholder="0.00" /></label>
                <label className="form-field"><span>Discount</span><input type="number" step="0.01" value={invoice.discount_amount ?? ""} onChange={(event) => setField("discount_amount", event.target.value)} placeholder="0.00" /></label>
                <label className="form-field"><span>Total amount</span><input className="total-input" type="number" step="0.01" value={invoice.total_amount ?? ""} onChange={(event) => setField("total_amount", event.target.value)} placeholder="0.00" /></label>
              </div>
            </div>
            {error && <div className="inline-error"><AlertCircle size={16} />{error}</div>}
          </div>
        </div>

        <footer className="drawer-footer">
          <button
            className="button button-danger delete-button"
            disabled={saving || deleting || loading}
            onClick={() => void removeInvoice()}
          >
            {deleting ? <LoaderCircle className="spin" size={15} /> : <Trash2 size={15} />}
            {deleting ? "Deleting..." : "Delete"}
          </button>
          {invoice.status === "failed" && (
            <button className="button button-outline" disabled={saving || deleting || loading} onClick={() => void retryExtraction()}>
              {saving ? <LoaderCircle className="spin" size={15} /> : <RotateCw size={15} />} Retry extraction
            </button>
          )}
          <button className="button button-outline" disabled={saving || deleting} onClick={onClose}>Cancel</button>
          <button className="button button-primary save-button" disabled={saving || deleting || loading} onClick={() => void save(true)}>
            {saving ? <LoaderCircle className="spin" size={16} /> : <Check size={16} />}
            {saving ? "Saving..." : "Save & Verify"}
          </button>
        </footer>
      </section>
    </div>
  );
}
