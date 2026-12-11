import { useState } from "react";
import type { FormEvent } from "react";
import {
  ArrowRight, BadgeCheck, FileCheck2, FileText, LockKeyhole, ReceiptText, ShieldCheck, Sparkles,
} from "lucide-react";
import { signIn, signUp, type AuthUser } from "../api/client";

interface AuthScreenProps {
  onAuthenticated: (user: AuthUser) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const user = mode === "signup"
        ? await signUp(fullName, email, password)
        : await signIn(email, password);
      onAuthenticated(user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not authenticate.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-story">
        <a href="#" className="brand-lockup auth-brand" aria-label="AutoBill home">
          <span className="brand-mark"><ReceiptText size={20} /></span>
          <span>auto<span>bill</span></span>
        </a>
        <div className="auth-story-copy">
          <span className="auth-kicker"><Sparkles size={14} /> YOUR FINANCE WORKSPACE</span>
          <h1>Every receipt,<br /><em>under control.</em></h1>
          <p>Turn scattered invoices into clear, searchable records. Review the details, keep your data private, and get back to business.</p>
          <div className="auth-preview" aria-hidden="true">
            <div className="preview-toolbar"><span className="preview-dot" /><span className="preview-dot" /><span className="preview-dot" /><span className="preview-file">march-expenses.pdf</span><BadgeCheck size={16} /></div>
            <div className="preview-sheet">
              <div className="preview-sheet-top"><span className="preview-logo">NORTHLINE</span><span className="preview-invoice">INVOICE <b>#NL-2048</b></span></div>
              <div className="preview-lines"><span /><span /><span /><span /></div>
              <div className="preview-total"><span>Total extracted</span><strong>$1,284.50</strong><small><BadgeCheck size={12} /> Ready to review</small></div>
            </div>
            <div className="preview-float"><FileCheck2 size={17} /><span><b>Details captured</b><small>12 fields · 3 line items</small></span></div>
          </div>
        </div>
        <div className="auth-trust"><ShieldCheck size={15} /> Your documents are private to your account</div>
      </section>

      <section className="auth-form-side">
        <div className="auth-mobile-brand">
          <span className="brand-mark"><ReceiptText size={19} /></span>
          <span>auto<span>bill</span></span>
        </div>
        <div className="auth-form-wrap">
          <div className="auth-form-heading">
            <span className="auth-form-icon"><LockKeyhole size={18} /></span>
            <p>{mode === "signup" ? "Get started for free" : "Welcome back"}</p>
            <h2>{mode === "signup" ? "Create your account" : "Sign in to AutoBill"}</h2>
            <span>{mode === "signup" ? "Your documents, organized from day one." : "Your finance workspace is ready when you are."}</span>
          </div>
          <div className="auth-tabs" role="tablist" aria-label="Account access">
            <button type="button" className={mode === "login" ? "auth-tab active" : "auth-tab"} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
            <button type="button" className={mode === "signup" ? "auth-tab active" : "auth-tab"} onClick={() => { setMode("signup"); setError(""); }}>Create account</button>
          </div>
          <form className="auth-form" onSubmit={(event) => void submit(event)}>
            {mode === "signup" && (
              <label className="auth-field"><span>Full name</span><input autoComplete="name" required maxLength={120} value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Your name" /></label>
            )}
            <label className="auth-field"><span>Work email</span><input type="email" autoComplete="email" required maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
            <label className="auth-field"><span>Password</span><input type="password" autoComplete={mode === "signup" ? "new-password" : "current-password"} required minLength={mode === "signup" ? 12 : 1} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === "signup" ? "At least 12 characters" : "Your password"} /></label>
            {error && <div className="auth-error" role="alert">{error}</div>}
            <button className="auth-submit" disabled={submitting} type="submit">
              {submitting ? "Please wait…" : mode === "signup" ? "Create account" : "Sign in"}
              {!submitting && <ArrowRight size={17} />}
            </button>
          </form>
          <div className="auth-security"><LockKeyhole size={13} /> Encrypted sign-in · Private workspace</div>
          <div className="auth-value-list">
            <span><FileText size={15} /> One place for every document</span>
            <span><ShieldCheck size={15} /> Only you can access your invoices</span>
          </div>
        </div>
        <footer className="auth-legal">By continuing, you agree to keep your account credentials secure.</footer>
      </section>
    </main>
  );
}
