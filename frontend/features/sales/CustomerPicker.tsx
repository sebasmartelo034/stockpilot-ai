"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Modal } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import type { Customer, SaleDetail } from "@/types/sales";
import { CustomerFields, emptyCustomer, type CustomerFormValue } from "./CustomerForm";

export type CustomerChoice = { customer_id?: string; final_consumer?: boolean; new?: CustomerFormValue };

/** Buscar un cliente, usar Consumidor Final o crear uno nuevo. */
export function CustomerPicker({
  hint,
  onChoose,
  onClose,
}: {
  hint?: SaleDetail["customer_hint"];
  onChoose: (choice: CustomerChoice, label: string) => Promise<void>;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"search" | "new">(hint?.id_number ? "new" : "search");
  const [q, setQ] = useState(hint?.id_number || hint?.name || "");
  const [results, setResults] = useState<Customer[] | null>(null);
  const [form, setForm] = useState<CustomerFormValue>(() => emptyCustomer(hint));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (mode !== "search") return;
    const t = setTimeout(() => {
      api<{ results: Customer[] }>(`/customers?q=${encodeURIComponent(q.trim())}&limit=20`)
        .then((r) => setResults(r.results))
        .catch((e: ApiError) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q, mode]);

  async function choose(choice: CustomerChoice, label: string) {
    setBusy(true);
    setError(null);
    try {
      await onChoose(choice, label);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <Modal
      title="Cliente de la venta"
      onClose={onClose}
      wide
      footer={
        mode === "new" ? (
          <>
            <button className="btn-secondary" onClick={() => setMode("search")} disabled={busy}>Volver a buscar</button>
            <button className="btn-primary" disabled={busy || !form.id_number.trim() || form.name.trim().length < 3} onClick={() => choose({ new: form }, form.name)}>
              {busy ? "Guardando…" : "Crear cliente y usarlo"}
            </button>
          </>
        ) : undefined
      }
    >
      {mode === "search" ? (
        <>
          <div className="mb-4 flex flex-wrap gap-2">
            <button className="btn-secondary" disabled={busy} onClick={() => choose({ final_consumer: true }, "Consumidor Final")}>Usar Consumidor Final</button>
            <button className="btn-secondary" disabled={busy} onClick={() => setMode("new")}>Crear cliente nuevo</button>
          </div>
          <label htmlFor="cp-q" className="label">Buscar por nombre o número de documento</label>
          <input id="cp-q" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ej.: 1067939941 o Mary Cruz" autoFocus />
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
          {results && (
            <ul className="mt-3 max-h-80 divide-y divide-line overflow-y-auto rounded-md border border-line">
              {results.length === 0 && (
                <li className="px-3 py-3 text-sm text-ink-muted">
                  No hay clientes con ese dato.{" "}
                  <button className="text-pilot underline" onClick={() => { setForm(emptyCustomer({ ...hint, id_number: /^\d+$/.test(q.trim()) ? q.trim() : hint?.id_number, name: /^\d+$/.test(q.trim()) ? hint?.name : q.trim() })); setMode("new"); }}>
                    Crearlo
                  </button>
                </li>
              )}
              {results.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{c.name}</p>
                    <p className="font-mono text-xs text-ink-muted">
                      {c.id_type} {c.id_number}{c.check_digit ? `-${c.check_digit}` : ""}
                      {c.phone ? ` · ${c.phone}` : ""}
                      {c.source === "local" && <span className="font-sans text-warn"> · creado en StockPilot</span>}
                    </p>
                  </div>
                  <button className="btn-secondary h-8" disabled={busy} onClick={() => choose({ customer_id: c.id }, c.name)}>Elegir</button>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <>
          <p className="mb-4 text-sm text-ink-muted">
            El cliente se guarda en StockPilot. Si no existe en Siigo, el POS te pedirá crearlo al facturar: usa estos mismos datos.
          </p>
          <CustomerFields value={form} onChange={setForm} idPrefix="cp" />
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
        </>
      )}
    </Modal>
  );
}
