export type User = { id: string; email: string; full_name: string; role: "admin" | "operator"; mfa_enabled: boolean };

export type InvoiceStatus =
  | "uploaded"
  | "extracting"
  | "needs_review"
  | "ready"
  | "approved"
  | "registered"
  | "rejected"
  | "failed";

export type InvoiceSummary = {
  id: string;
  status: InvoiceStatus;
  source_kind: "xml" | "zip" | "pdf" | "image";
  supplier_name: string | null;
  supplier_nit: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  total: string | null;
  created_at: string;
  siigo_document_ref: string | null;
  error_message: string | null;
  rejected_reason: string | null;
};

export type Option = { action: string; label: string; code?: string; score?: number; note?: string };

export type Question = {
  id: string;
  line_no: number | null;
  field: string | null;
  kind: string;
  question: string;
  options: Option[];
  blocking: boolean;
  status: "open" | "postponed" | "answered" | "not_applicable" | "resolved";
  answer: Record<string, unknown> | null;
};

export type MatchStatus = "pending" | "proposed" | "confirmed" | "unknown" | "create_new" | "excluded";

export type Line = {
  id: string;
  line_no: number;
  name: string;
  supplier_code: string | null;
  barcode: string | null;
  brand: string | null;
  unit: string | null;
  quantity: string | null;
  unit_price: string | null;
  discount: string | null;
  vat_rate: string | null;
  vat_amount: string | null;
  subtotal: string | null;
  total: string | null;
  attributes: Record<string, string>;
  match_status: MatchStatus;
  match_level: "exact" | "high" | "medium" | "low" | null;
  match_method: string | null;
  match_confidence: string | null;
  match_candidates: Option[];
  siigo_code: string | null;
  siigo_name: string | null;
  new_product: Record<string, string> | null;
  unit_cost: string | null;
  previous_cost: string | null;
  cost_variation_pct: string | null;
  current_sale_price: string | null;
};

export type ExportFile = {
  id: string;
  kind: "association_guide" | "new_products" | "price_update";
  invoice_id: string | null;
  filename: string;
  rows: number;
  created_at: string;
  imported_at: string | null;
};

export type InvoiceDetail = InvoiceSummary & {
  supplier_dv: string | null;
  invoice_prefix: string | null;
  cufe: string | null;
  due_date: string | null;
  currency: string | null;
  payment_form: string | null;
  observations: string | null;
  subtotal: string | null;
  discount_total: string | null;
  vat_total: string | null;
  other_taxes_total: string | null;
  withholdings_total: string | null;
  warnings: string[];
  validation: { ok: boolean; issues: { code: string; message: string; line_no: number | null; field: string | null }[] };
  approved_at: string | null;
  registered_at: string | null;
  lines: Line[];
  questions: Question[];
  exports: ExportFile[];
};

export type ApprovalSummary = {
  lines_to_register: number;
  excluded: number;
  new_products: { code: string; name: string }[];
  proposed_unreviewed: { line_no: number; name: string; code: string; siigo_name: string }[];
  mappings_to_save: number;
};

export type Paged<T> = { total: number; page?: number; page_size?: number; results: T[] };

export type CatalogInfo =
  | { loaded: false }
  | {
      loaded: true;
      id: string;
      filename: string;
      product_count: number;
      active_count: number;
      imported_at: string;
      warnings: string[];
      mappings: number;
    };

export type CatalogProduct = {
  code: string;
  name: string;
  barcode: string | null;
  active: boolean;
  sale_price_1: string | null;
  charge_tax: string | null;
};

export type PriceChange = {
  id: string;
  siigo_code: string;
  product_name: string;
  invoice_id: string | null;
  previous_cost: string | null;
  new_cost: string;
  cost_variation_pct: string | null;
  current_price: string | null;
  current_margin_pct: string | null;
  suggested_price: string | null;
  suggested_margin_pct: string | null;
  approved_price: string | null;
  status: "suggested" | "approved" | "exported" | "dismissed";
  created_at: string;
};

export type AppSettings = {
  matching: { high: number; medium: number; ambiguity_gap: number };
  costs: { vat_is_cost: boolean };
  new_products: { code_prefix: string; category: string; inventory_control: "SI" | "NO" };
  pricing_rule: { mode: "margin" | "markup"; percent: string; rounding_step: string | null; max_cost_variation_pct: string | null } | null;
  ai_configured: boolean;
  ai_model: string;
};

export type Dashboard = {
  invoices: { registered: number; pending: number; needs_review: number; approved: number; total: number };
  products: { identified: number; unknown: number; new: number };
  cost_changes: number;
  sales: { needs_info: number; to_approve: number; to_register: number; registered: number };
  prices_pending: number;
  files_pending_import: number;
  catalog: { loaded: boolean; product_count: number; imported_at: string | null };
  ai_configured: boolean;
  recent_operations: { id: number; action: string; user: string | null; entity_type: string | null; entity_id: string | null; created_at: string }[];
};

export type AuditEntry = {
  id: number;
  action: string;
  user: string | null;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
};
