import { useState } from "react";
import type { FormEvent } from "react";
import { LoaderCircle, MessageCircle, Send, Sparkles } from "lucide-react";
import { askReceipts } from "../api/client";
import type { ReceiptAnswer } from "../types/invoice";

type Message = { question: string; result?: ReceiptAnswer; error?: string };

export function ReceiptAssistant({ onOpenInvoice }: { onOpenInvoice: (id: string) => void }) {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setQuestion("");
    setBusy(true);
    try {
      const history = messages.filter((message) => message.result).map((message) => message.question).slice(-6);
      const result = await askReceipts(text, history);
      setMessages((current) => [...current, { question: text, result }]);
    } catch (reason) {
      setMessages((current) => [...current, {
        question: text, error: reason instanceof Error ? reason.message : "Unable to answer.",
      }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="assistant-card" aria-labelledby="assistant-title">
      <div className="assistant-heading">
        <span className="assistant-icon"><Sparkles size={18} /></span>
        <div><h2 id="assistant-title">Ask Your Business</h2><p>Answers use your own records and separate currencies.</p></div>
      </div>
      <div className="assistant-messages" aria-live="polite">
        {messages.length === 0 && <p className="assistant-hint"><MessageCircle size={15} /> Try “Which product generated the most sales revenue this year?” or “Is saal kis product ki sales sabse zyada hain?”</p>}
        {messages.map((message, index) => (
          <div className="assistant-exchange" key={index}>
            <p className="assistant-question">{message.question}</p>
            {message.error ? <p className="inline-error" role="alert">{message.error}</p> : message.result && (
              <div className="assistant-answer">
                <p className="assistant-text">{message.result.answer}</p>
                {message.result.cached && <small>⚡ Instant answer from cache — your data has not changed since it was calculated.</small>}
                {message.result.filters_applied && <small>Dates: {message.result.start_date ?? "any start"} to {message.result.end_date ?? "any end"} · Currency: {message.result.currency ?? "all (separate)"}{message.result.category ? ` · Category: ${message.result.category}` : ""}{message.result.vendor ? ` · Vendor contains: ${message.result.vendor}` : ""}{message.result.item_description ? ` · Item contains: ${message.result.item_description}` : ""} · Operation: {message.result.operation} · Group: {message.result.group_by}{message.result.operation !== "business" && message.result.operation !== "count" && message.result.operation !== "list" ? ` · Amount: ${message.result.amount_field}` : ""}</small>}
                {message.result.business_type && <small className="business-filters">Type: {message.result.business_type} ({message.result.metric === "vendors" ? "returns excluded" : "including returns"}) · Metric: {message.result.metric}{message.result.product ? ` · Product: ${message.result.product}` : ""}{message.result.compare_start_date ? ` · Comparison: ${message.result.compare_start_date} to ${message.result.compare_end_date}` : ""}</small>}
                {message.result.references.length > 0 && (
                  <details><summary>Invoice references ({message.result.references.length})</summary>
                    <ul>{message.result.references.map((reference) => <li key={reference.id}>
                      <button type="button" className="reference-link" onClick={() => onOpenInvoice(reference.id)}>{reference.vendor_name ?? "Unknown vendor"} · {reference.invoice_number ?? reference.id}</button> · {reference.invoice_date ?? "date unknown"} · {reference.currency} {reference.total_amount}
                    </li>)}</ul>
                  </details>
                )}
                {message.result.line_references.length > 0 && (
                  <details><summary>Contributing line items ({message.result.line_references.length})</summary>
                    <ul>{message.result.line_references.map((reference) => <li key={reference.line_item_id}>
                      <button type="button" className="reference-link" onClick={() => onOpenInvoice(reference.invoice_id)}>{reference.invoice_number ?? reference.invoice_id}</button>
                      {" · "}{reference.invoice_date ?? "date unknown"} · {reference.vendor_name ?? "Unknown vendor"} · {reference.description}
                      {reference.product_name !== reference.description ? ` (group: ${reference.product_name})` : ""}
                      {" · "}{reference.currency} {reference.total_price ?? "line amount missing"} · {reference.quantity_confirmed ? `${reference.quantity} ${reference.unit}` : "quantity not confirmed"}
                    </li>)}</ul>
                  </details>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      <form className="assistant-form" onSubmit={(event) => void submit(event)}>
        <label className="sr-only" htmlFor="receipt-question">Ask a question about your receipts</label>
        <input id="receipt-question" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask about your spending…" maxLength={500} required />
        <button className="button button-primary" disabled={busy || !question.trim()} type="submit">
          {busy ? <LoaderCircle size={16} className="spin" /> : <Send size={16} />} Ask
        </button>
      </form>
      <p className="assistant-footnote">Ask anything: what this system is, how to use it, or questions about your products, sales, purchases and invoices in English or Roman Urdu. Check the interpreted filters on data answers.</p>
    </section>
  );
}
