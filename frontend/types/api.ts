export type User = { id: string; email: string; full_name: string; role: "admin" | "operator" };

export type SiigoStatus = {
  configured: boolean;
  username_masked: string | null;
  partner_id: string;
  last_test_at: string | null;
  last_test_ok: boolean | null;
  last_error: string | null;
  token_valid_until: string | null;
};

export type Paged<T> = { page: number; page_size: number; total: number | null; results: T[] };

export type SiigoProductRow = {
  id: string;
  code: string;
  name: string;
  reference: string | null;
  brand: string | null;
  barcode: string | null;
  active: boolean | null;
  available_quantity: number | null;
  sale_price: number | null;
  unit: string | null;
};

export type SiigoSupplierRow = { id: string; identification: string; check_digit: string | null; name: string; active: boolean | null };

export type SiigoPurchaseRow = {
  id: string;
  name: string | null;
  date: string | null;
  supplier: string | null;
  provider_invoice: { prefix?: string; number?: string } | null;
  total: number | null;
};

export type Dashboard = {
  invoices: { processed: number; pending: number; approved: number; total: number };
  products: { identified: number; unknown: number };
  cost_changes: number;
  recent_operations: { id: number; action: string; entity_type: string | null; entity_id: string | null; created_at: string }[];
  siigo: { configured: boolean; last_test_ok: boolean | null; last_test_at: string | null };
};
