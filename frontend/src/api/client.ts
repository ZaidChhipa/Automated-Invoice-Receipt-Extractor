import type { Invoice, InvoiceFilters, InvoiceInsights, InvoiceUpdate, ReceiptAnswer } from "../types/invoice";

const API_BASE = (
  import.meta.env.VITE_API_URL ?? `${window.location.protocol}//${window.location.hostname}:8000`
).replace(/\/$/, "");

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
}

async function ensureOk(response: Response): Promise<void> {
  if (response.ok) return;
  let message = `Request failed (${response.status})`;
  try {
    const body = await response.json();
    message = body.detail ?? message;
  } catch {
    // Keep the HTTP status message when the server does not return JSON.
  }
  throw new Error(message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { ...init, credentials: "include" });
  await ensureOk(response);
  return response.json() as Promise<T>;
}

export function getCurrentUser(): Promise<AuthUser | null> {
  return request("/api/auth/me");
}

export function signIn(email: string, password: string): Promise<AuthUser> {
  return request("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function signUp(fullName: string, email: string, password: string): Promise<AuthUser> {
  return request("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ full_name: fullName, email, password }),
  });
}

export async function signOut(): Promise<void> {
  const response = await fetch(`${API_BASE}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
  });
  await ensureOk(response);
}

function queryString(filters: InvoiceFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function getInvoices(filters: InvoiceFilters = {}): Promise<Invoice[]> {
  return request(`/api/invoices${queryString(filters)}`);
}

export function getInvoice(id: string): Promise<Invoice> {
  return request(`/api/invoices/${encodeURIComponent(id)}`);
}

export function getInvoiceInsights(id: string): Promise<InvoiceInsights> {
  return request(`/api/invoices/${encodeURIComponent(id)}/insights`);
}

export function askReceipts(question: string, history: string[]): Promise<ReceiptAnswer> {
  return request("/api/assistant/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });
}

export function uploadInvoices(files: File[], onProgress: (progress: number) => void): Promise<Invoice[]> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    files.forEach((file) => formData.append("files", file));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/api/invoices/upload`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onerror = () => reject(new Error("Could not connect to the API. Check that the backend is running."));
    xhr.onload = () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        try {
          reject(new Error(JSON.parse(xhr.responseText).detail ?? `Upload failed (${xhr.status})`));
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`));
        }
        return;
      }
      onProgress(100);
      resolve(JSON.parse(xhr.responseText) as Invoice[]);
    };
    xhr.send(formData);
  });
}

export function updateInvoice(id: string, payload: InvoiceUpdate): Promise<Invoice> {
  return request(`/api/invoices/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function retryInvoice(id: string): Promise<Invoice> {
  return request(`/api/invoices/${encodeURIComponent(id)}/retry`, { method: "POST" });
}

export async function deleteInvoice(id: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/invoices/${encodeURIComponent(id)}`, {
    method: "DELETE",
    credentials: "include",
  });
  await ensureOk(response);
}

export async function exportInvoices(format: "xlsx" | "csv", ids?: string[], filters: InvoiceFilters = {}): Promise<void> {
  const selected = ids !== undefined;
  const path = selected
    ? "/api/invoices/export"
    : `/api/invoices/export/${format}${queryString(filters)}`;
  const response = await fetch(`${API_BASE}${path}`, selected
    ? {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoice_ids: ids, format }),
        credentials: "include",
      }
    : { credentials: "include" });
  if (!response.ok) {
    let message = `Export failed (${response.status})`;
    try {
      message = (await response.json()).detail ?? message;
    } catch {
      // Keep the HTTP status message for non-JSON responses.
    }
    throw new Error(message);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = format === "xlsx" ? "invoices_export.xlsx" : "invoices_export.csv";
  anchor.click();
  URL.revokeObjectURL(url);
}

export function previewUrl(path: string): string {
  return `${API_BASE}${path}`;
}
