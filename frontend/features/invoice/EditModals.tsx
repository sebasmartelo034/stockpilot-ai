"use client";

import { FormEvent, useState } from "react";
import { ErrorNote, Modal } from "@/components/ui";
import { ApiError } from "@/services/api";
import type { InvoiceDetail, Line } from "@/types/api";

type FieldDef = { key: string; label: string; type?: "text" | "date" | "number"; mono?: boolean };

const HEADER_FIELDS: FieldDef[] = [
  { key: "supplier_name", label: "Proveedor" },
  { key: "supplier_nit", label: "NIT (con o sin DV)", mono: true },
  { key: "invoice_number", label: "Número de factura", mono: true },
  { key: "issue_date", label: "Fecha de emisión", type: "date" },
  { key: "due_date", label: "Fecha de vencimiento", type: "date" },
  { key: "payment_form", label: "Forma de pago" },
  { key: "subtotal", label: "Subtotal", type: "number" },
  { key: "vat_total", label: "IVA", type: "number" },
  { key: "discount_total", label: "Descuento global", type: "number" },
  { key: "withholdings_total", label: "Retenciones", type: "number" },
  { key: "total", label: "Total a pagar", type: "number" },
];

const LINE_FIELDS: FieldDef[] = [
  { key: "name", label: "Descripción" },
  { key: "supplier_code", label: "Código del proveedor", mono: true },
  { key: "barcode", label: "Código de barras", mono: true },
  { key: "quantity", label: "Cantidad", type: "number" },
  { key: "unit_price", label: "Valor unitario (sin IVA)", type: "number" },
  { key: "discount", label: "Descuento (valor)", type: "number" },
  { key: "vat_rate", label: "% IVA", type: "number" },
  { key: "vat_amount", label: "Valor IVA", type: "number" },
  { key: "subtotal", label: "Subtotal sin impuestos", type: "number" },
  { key: "total", label: "Total con impuestos", type: "number" },
  { key: "lot", label: "Lote" },
  { key: "expiry_date", label: "Fecha de vencimiento", type: "date" },
  { key: "invima", label: "Registro INVIMA", mono: true },
];

function FieldsForm({
  title,
  fields,
  initial,
  focus,
  onSave,
  onClose,
}: {
  title: string;
  fields: FieldDef[];
  initial: Record<string, string>;
  focus?: string | null;
  onSave: (changes: Record<string, string | null>) => Promise<void>;
  onClose: () => void;
}) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const changes: Record<string, string | null> = {};
    for (const f of fields) {
      const v = (values[f.key] ?? "").trim();
      if (v !== (initial[f.key] ?? "")) changes[f.key] = v === "" ? null : v;
    }
    if (Object.keys(changes).length === 0) return onClose();
    setBusy(true);
    setError(null);
    try {
      await onSave(changes);
    } catch (err) {
      setError((err as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <Modal
      title={title}
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose}>Cancelar</button>
          <button type="submit" form="edit-form" className="btn-primary" disabled={busy}>{busy ? "Guardando…" : "Guardar cambios"}</button>
        </>
      }
    >
      <form id="edit-form" onSubmit={submit}>
        <p className="mb-4 text-sm text-ink-muted">Corrige solo lo que no coincida con el documento. El valor original queda guardado en el historial.</p>
        <div className="grid gap-4 md:grid-cols-2">
          {fields.map((f) => (
            <div key={f.key} className={f.key === "name" || f.key === "supplier_name" ? "md:col-span-2" : ""}>
              <label className="label" htmlFor={`f-${f.key}`}>{f.label}</label>
              <input
                id={`f-${f.key}`}
                className={`field ${f.mono ? "font-mono" : ""} ${f.type === "number" ? "num" : ""}`}
                type={f.type === "date" ? "date" : "text"}
                inputMode={f.type === "number" ? "decimal" : undefined}
                value={values[f.key] ?? ""}
                autoFocus={focus === f.key}
                onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
              />
            </div>
          ))}
        </div>
        {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}
      </form>
    </Modal>
  );
}

export function HeaderEditModal({ inv, focus, onSave, onClose }: { inv: InvoiceDetail; focus?: string | null; onSave: (c: Record<string, string | null>) => Promise<void>; onClose: () => void }) {
  const initial: Record<string, string> = {};
  for (const f of HEADER_FIELDS) {
    const v = (inv as unknown as Record<string, unknown>)[f.key];
    initial[f.key] = v === null || v === undefined ? "" : String(v);
  }
  return <FieldsForm title="Corregir encabezado" fields={HEADER_FIELDS} initial={initial} focus={focus} onSave={onSave} onClose={onClose} />;
}

export function LineEditModal({ line, focus, onSave, onClose }: { line: Line; focus?: string | null; onSave: (c: Record<string, string | null>) => Promise<void>; onClose: () => void }) {
  const initial: Record<string, string> = {};
  for (const f of LINE_FIELDS) {
    const v = f.key in line ? (line as unknown as Record<string, unknown>)[f.key] : line.attributes?.[f.key];
    initial[f.key] = v === null || v === undefined ? "" : String(v);
  }
  return <FieldsForm title={`Corregir línea ${line.line_no}`} fields={LINE_FIELDS} initial={initial} focus={focus} onSave={onSave} onClose={onClose} />;
}
