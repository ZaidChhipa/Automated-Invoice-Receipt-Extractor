import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowUpRight, CircleHelp, FileCheck2, Files, FileSpreadsheet, LoaderCircle,
  LogOut, ReceiptText, Sparkles, WalletCards,
} from "lucide-react";
import { exportInvoices, getCurrentUser, getInvoice, getInvoices, signOut, uploadInvoices, type AuthUser } from "./api/client";
import { AuthScreen } from "./components/AuthScreen";
import { InvoiceTable } from "./components/InvoiceTable";
import { ReceiptAssistant } from "./components/ReceiptAssistant";
import { ReviewDrawer } from "./components/ReviewDrawer";
import { UploadZone } from "./components/UploadZone";
import type { Invoice, InvoiceFilters } from "./types/invoice";

function amount(value: Invoice["total_amount"]): number {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [activeInvoice, setActiveInvoice] = useState<Invoice | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  useEffect(() => {
    let active = true;
    getCurrentUser()
      .then((currentUser) => { if (active) setUser(currentUser); })
      .catch(() => { if (active) setUser(null); })
      .finally(() => { if (active) setAuthLoading(false); });
    return () => { active = false; };
  }, []);

  const filters = useMemo<InvoiceFilters>(() => ({
    search: search.trim() || undefined,
    status: status || undefined,
    start_date: startDate || undefined,
    end_date: endDate || undefined,
  }), [search, status, startDate, endDate]);

  const refresh = useCallback(async () => {
    try {
      const rows = await getInvoices(filters);
      setInvoices(rows);
      setLastUpdated(new Date());
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load invoices.");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => { if (user) void refresh(); }, [refresh, user]);

  const processing = invoices.some((invoice) => invoice.status === "pending" || invoice.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const interval = window.setInterval(() => { void refresh(); }, 3000);
    return () => window.clearInterval(interval);
  }, [processing, refresh]);

  const spendByCurrency = new Map<string, number>();
  invoices.filter((invoice) => invoice.status !== "failed").forEach((invoice) => {
    spendByCurrency.set(invoice.currency, (spendByCurrency.get(invoice.currency) ?? 0) + amount(invoice.total_amount));
  });
  const spendEntries = [...spendByCurrency.entries()];
  const formattedSpend = spendEntries.length
    ? `${spendEntries.slice(0, 2).map(([currency, total]) => {
        try {
          return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(total);
        } catch {
          return `${currency} ${total.toFixed(0)}`;
        }
      }).join(" · ")}${spendEntries.length > 2 ? ` +${spendEntries.length - 2} currencies` : ""}`
    : "—";
  const needsReview = invoices.filter((invoice) => invoice.status === "needs_review").length;
  const verified = invoices.filter((invoice) => invoice.status === "verified").length;

  async function handleUpload(files: File[], progress: (value: number) => void) {
    await uploadInvoices(files, progress);
    setSelected(new Set());
    await refresh();
  }

  async function handleSignOut() {
    try {
      await signOut();
      setUser(null);
      setInvoices([]);
      setSelected(new Set());
      setActiveInvoice(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not sign out.");
    }
  }

  function selectOne(id: string, checked: boolean) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  function selectAll(checked: boolean) {
    setSelected((previous) => {
      const next = new Set(previous);
      invoices.forEach((invoice) => checked ? next.add(invoice.id) : next.delete(invoice.id));
      return next;
    });
  }

  async function handleExport(format: "xlsx" | "csv", selectedOnly: boolean) {
    setExporting(true);
    setError("");
    try {
      await exportInvoices(format, selectedOnly ? [...selected] : undefined, selectedOnly ? {} : filters);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Export failed.");
    } finally {
      setExporting(false);
    }
  }

  function savedInvoice(updated: Invoice) {
    setInvoices((previous) => previous.map((invoice) => invoice.id === updated.id ? updated : invoice));
    setSelected((previous) => {
      const next = new Set(previous);
      next.delete(updated.id);
      return next;
    });
  }

  function deletedInvoice(id: string) {
    setInvoices((previous) => previous.filter((invoice) => invoice.id !== id));
    setSelected((previous) => {
      const next = new Set(previous);
      next.delete(id);
      return next;
    });
  }

  async function openReferencedInvoice(id: string) {
    try {
      setActiveInvoice(await getInvoice(id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not open invoice.");
    }
  }

  if (authLoading) {
    return <div className="auth-loading"><span className="brand-mark"><ReceiptText size={20} /></span><span>Loading your workspace…</span></div>;
  }
  if (!user) return <AuthScreen onAuthenticated={setUser} />;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a href="#" className="brand-lockup" aria-label="AutoBill home">
          <span className="brand-mark"><ReceiptText size={20} /></span>
          <span>auto<span>bill</span></span>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <button className="nav-item nav-active" aria-label="Invoices"><Files size={17} /><span>Invoices</span><span className="nav-count">{invoices.length}</span></button>
        <div className="sidebar-divider" />
        <div className="sidebar-tip">
          <span className="tip-icon"><Sparkles size={16} /></span>
          <strong>Smart extraction</strong>
          <p>Upload receipts and let AI capture the details for you.</p>
        </div>
        <div className="sidebar-bottom">
          <a className="help-link" href="https://ai.google.dev/gemini-api/docs" target="_blank" rel="noreferrer"><CircleHelp size={16} /> Help center <ArrowUpRight size={13} /></a>
          <div className="profile-card">
            <span className="profile-avatar">{user.full_name.slice(0, 1).toUpperCase()}</span>
            <span className="profile-details"><strong>{user.full_name}</strong><small>{user.email}</small></span>
            <button type="button" className="signout-button" onClick={() => void handleSignOut()} aria-label="Sign out" title="Sign out"><LogOut size={15} /></button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <strong>Invoices</strong></div>
          <div className="topbar-meta"><span className="live-dot" /> All changes saved</div>
        </header>
        <div className="page-content">
          <section className="page-heading">
            <div><span className="eyebrow">YOUR FINANCE HUB</span><h1>Invoices</h1><p>Extract, review, and organize all your documents in one place.</p></div>
            <div className="updated-note">{processing ? <><LoaderCircle size={14} className="spin" /> Processing documents</> : lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}</div>
          </section>

          {error && <div className="page-error"><span>{error}</span><button onClick={() => setError("")}>Dismiss</button></div>}

          <section className="stats-grid" aria-label="Invoice summary">
            <article className="stat-card">
              <span className="stat-icon stat-blue"><Files size={18} /></span>
              <span className="stat-label">Total invoices</span>
              <strong>{loading ? "—" : invoices.length}</strong>
              <small>In the current view</small>
              <span className="stat-decoration"><Files size={52} /></span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-green"><WalletCards size={18} /></span>
              <span className="stat-label">Total spend</span>
              <strong>{loading ? "—" : formattedSpend}</strong>
              <small>By currency · Excludes failed extractions</small>
              <span className="stat-decoration"><WalletCards size={52} /></span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-amber"><FileCheck2 size={18} /></span>
              <span className="stat-label">Needs review</span>
              <strong>{loading ? "—" : needsReview}</strong>
              <small>{verified} verified {verified === 1 ? "document" : "documents"}</small>
              <span className="stat-decoration"><FileSpreadsheet size={52} /></span>
            </article>
          </section>

          <UploadZone onUpload={handleUpload} />
          <ReceiptAssistant key={user.id} onOpenInvoice={(id) => void openReferencedInvoice(id)} />

          <InvoiceTable
            invoices={invoices}
            selected={selected}
            onSelect={selectOne}
            onSelectAll={selectAll}
            onOpen={setActiveInvoice}
            search={search}
            onSearch={setSearch}
            status={status}
            onStatus={setStatus}
            startDate={startDate}
            endDate={endDate}
            onStartDate={setStartDate}
            onEndDate={setEndDate}
            onExport={(format, selectedOnly) => void handleExport(format, selectedOnly)}
            exporting={exporting}
          />
          <footer className="page-footer"><span>AutoBill keeps your invoice data organized and export-ready.</span><span>© 2026 AutoBill</span></footer>
        </div>
      </main>
      {activeInvoice && (
        <ReviewDrawer
          invoice={activeInvoice}
          onClose={() => setActiveInvoice(null)}
          onSaved={savedInvoice}
          onDeleted={deletedInvoice}
        />
      )}
    </div>
  );
}

export default App;
