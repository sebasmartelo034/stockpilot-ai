export type SaleStatus = "pendiente_informacion" | "pendiente_aprobacion" | "aprobada" | "registrada" | "cancelada";

export type Customer = {
  id: string;
  id_type: string;
  id_number: string;
  check_digit: string | null;
  name: string;
  phone: string | null;
  email: string | null;
  address: string | null;
  city: string | null;
  is_final_consumer: boolean;
  source: "local" | "siigo";
};

export type SaleCandidate = { code: string; name: string; score: number; level: string; conflicts: string[]; missing: string[] };

export type SaleLine = {
  id: string;
  line_no: number;
  requested_text: string;
  quantity: string | null;
  match_status: "pending" | "proposed" | "confirmed" | "unknown";
  match_level: string | null;
  match_candidates: SaleCandidate[];
  siigo_code: string | null;
  product_name: string | null;
  catalog_price: string | null;
  catalog_price_includes_vat: boolean | null;
  vat_rate: string | null;
  tax_label: string | null;
  unit_price: string | null;
  price_overridden: boolean;
  price_reason: string | null;
  mentioned_price: string | null;
  discount_pct: string;
  discount_amount: string | null;
  subtotal: string | null;
  vat_amount: string | null;
  total: string | null;
};

export type SalePayment = { method: string | null; said?: string; amount: string | null; reference: string | null; auto?: boolean };

export type SaleIssue = { code: string; message: string; blocking: boolean; line_id: string | null; admin: boolean };

export type SaleSummary = {
  id: string;
  status: SaleStatus;
  source: "texto" | "formulario";
  customer_name: string | null;
  customer_id_number: string | null;
  total: string | null;
  lines: number;
  pos_document_number: string | null;
  created_at: string;
  approved_at: string | null;
  registered_at: string | null;
};

export type SaleDetail = Omit<SaleSummary, "lines"> & {
  raw_text: string | null;
  customer: Customer | null;
  customer_snapshot: Customer | null;
  customer_hint: { id_type?: string; id_number?: string; name?: string; phone?: string; email?: string };
  lines: SaleLine[];
  payments: SalePayment[];
  payment_check: { paid: string; difference: string; ok: boolean } | null;
  subtotal: string | null;
  discount_total: string | null;
  vat_total: string | null;
  change_due: string | null;
  notes: string | null;
  warnings: string[];
  issues: SaleIssue[];
  requires_admin: boolean;
  interpreted_by: "ia" | "reglas" | null;
  cancelled_reason: string | null;
};

export type SalesConfig = {
  pos_prefix: string;
  max_discount_pct: number;
  price_column: number;
  payment_methods: string[];
  ai_enabled?: boolean;
};
