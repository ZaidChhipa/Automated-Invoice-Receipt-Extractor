export type InvoiceStatus =
  | "pending"
  | "processing"
  | "verified"
  | "needs_review"
  | "failed";
export type DocumentType = "unknown" | "sale" | "purchase" | "sale_return" | "purchase_return";

export interface LineItem {
  id?: string;
  description: string;
  product_name: string | null;
  quantity: number | string;
  unit: string | null;
  quantity_confirmed: boolean;
  unit_price: number | string | null;
  total_price: number | string | null;
}

export interface Invoice {
  id: string;
  file_name: string;
  file_path: string;
  mime_type: string;
  document_type: DocumentType;
  vendor_name: string | null;
  vendor_address: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal: number | string | null;
  tax_amount: number | string | null;
  discount_amount: number | string | null;
  total_amount: number | string | null;
  payment_method: string | null;
  category: string | null;
  category_confirmed: boolean;
  confidence_notes: string | null;
  status: InvoiceStatus;
  validation_notes: string | null;
  created_at: string;
  line_items: LineItem[];
}

export interface InvoiceInsights {
  warnings: { kind: "duplicate" | "unusual_total" | "arithmetic"; message: string; related_invoice_ids: string[] }[];
}

export interface ReceiptAnswer {
  answer: string;
  cached?: boolean;
  filters_applied: boolean;
  start_date: string | null;
  end_date: string | null;
  currency: string | null;
  category: string | null;
  vendor: string | null;
  item_description: string | null;
  operation: string | null;
  group_by: string | null;
  amount_field: string | null;
  business_type: string | null;
  metric: string | null;
  product: string | null;
  compare_start_date: string | null;
  compare_end_date: string | null;
  references: {
    id: string;
    vendor_name: string | null;
    invoice_number: string | null;
    invoice_date: string | null;
    currency: string;
    total_amount: number | string | null;
  }[];
  line_references: {
    invoice_id: string;
    line_item_id: string;
    invoice_number: string | null;
    invoice_date: string | null;
    vendor_name: string | null;
    description: string;
    product_name: string;
    currency: string;
    total_price: number | string | null;
    quantity: number | string;
    unit: string | null;
    quantity_confirmed: boolean;
  }[];
}

export interface InvoiceFilters {
  search?: string;
  status?: string;
  start_date?: string;
  end_date?: string;
}

export interface InvoiceUpdate {
  document_type: DocumentType;
  vendor_name: string | null;
  vendor_address: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal: number | null;
  tax_amount: number | null;
  discount_amount: number | null;
  total_amount: number | null;
  payment_method: string | null;
  category: string | null;
  line_items: LineItem[];
  approve: boolean;
}
