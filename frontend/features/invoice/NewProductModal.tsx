"use client";

import { FormEvent, useState } from "react";
import { ErrorNote, Modal } from "@/components/ui";
import { ApiError } from "@/services/api";
import type { Line } from "@/types/api";

const TAXES = ["", "1-IVA 19%", "2-IVA 5%", "22-IVA 0%", "23-IVA 16%", "16-Impoconsumo 8%"];

/** Datos del producto que se creará en Siigo con la plantilla de importación. */
export function NewProductModal({ line, onSave, onClose }: { line: Line; onSave: (row: Record<string, string>) => Promise<void>; onClose: () => void }) {
  const np = line.new_product ?? {};
  const [form, setForm] = useState({
    code: np.code ?? "",
    name: np.name ?? line.name.toUpperCase(),
    barcode: np.barcode ?? line.barcode ?? "",
    charge_tax: np.charge_tax ?? "",
    inventory_control: np.inventory_control ?? "SI",
    price_1: np.price_1 ?? "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const row: Record<string, string> = { ...form, code: form.code.trim(), name: form.name.trim() };
      if (!row.code) delete row.code; // el servidor sugiere el siguiente código libre
      await onSave(row);
    } catch (err) {
      setError((err as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <Modal
      title="Producto nuevo para Siigo"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose}>Cancelar</button>
          <button type="submit" form="np-form" className="btn-primary" disabled={busy || form.name.trim().length < 3}>
            {busy ? "Guardando…" : "Guardar producto nuevo"}
          </button>
        </>
      }
    >
      <form id="np-form" onSubmit={submit} className="space-y-4">
        <p className="text-sm text-ink-muted">
          Se incluirá en el archivo «Productos nuevos» que importarás en Siigo antes de registrar la compra. Revisa que el nombre
          diferencie talla, presentación o concentración.
        </p>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label" htmlFor="np-code">Código en Siigo</label>
            <input id="np-code" className="field font-mono" value={form.code} onChange={set("code")} placeholder="Automático (siguiente PD)" maxLength={30} />
          </div>
          <div>
            <label className="label" htmlFor="np-bar">Código de barras</label>
            <input id="np-bar" className="field font-mono" value={form.barcode} onChange={set("barcode")} maxLength={60} />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="np-name">Nombre del producto</label>
          <input id="np-name" className="field" value={form.name} onChange={set("name")} maxLength={200} required />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="label" htmlFor="np-tax">Impuesto</label>
            <select id="np-tax" className="field" value={form.charge_tax} onChange={set("charge_tax")}>
              {TAXES.map((t) => (
                <option key={t} value={t}>{t || "Sin impuesto"}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="np-inv">¿Controla inventario?</label>
            <select id="np-inv" className="field" value={form.inventory_control} onChange={set("inventory_control")}>
              <option value="SI">Sí</option>
              <option value="NO">No</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="np-price">Precio de venta 1</label>
            <input id="np-price" className="field num" inputMode="decimal" value={form.price_1} onChange={set("price_1")} placeholder="Opcional" />
          </div>
        </div>
        {error && <ErrorNote>{error}</ErrorNote>}
      </form>
    </Modal>
  );
}
