"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Modal } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { money } from "@/services/format";
import type { CatalogProduct, Option, Paged } from "@/types/api";

/** Buscar y elegir el producto de Siigo al que corresponde una línea. */
export function ProductPicker({
  lineName,
  candidates,
  onPick,
  onClose,
  context = "Línea de la factura:",
  title = "Elegir producto de Siigo",
}: {
  lineName: string;
  context?: string;
  title?: string;
  candidates: Option[];
  onPick: (code: string) => Promise<void>;
  onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<CatalogProduct[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    if (q.trim().length < 2) {
      setResults(null);
      return;
    }
    const t = setTimeout(() => {
      api<Paged<CatalogProduct>>(`/catalog/products?q=${encodeURIComponent(q.trim())}&page_size=20`)
        .then((r) => setResults(r.results))
        .catch((e: ApiError) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  async function pick(code: string) {
    setBusy(code);
    setError(null);
    try {
      await onPick(code);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(null);
    }
  }

  const sel = candidates.filter((c) => c.action === "select" && c.code);

  return (
    <Modal title={title} onClose={onClose} wide>
      <p className="text-sm text-ink-muted">{context}</p>
      <p className="mb-4 font-medium">{lineName}</p>

      {sel.length > 0 && (
        <>
          <h3 className="mb-2 text-sm font-semibold">Candidatos encontrados</h3>
          <ul className="mb-5 divide-y divide-line rounded-md border border-line">
            {sel.map((c) => (
              <li key={c.code} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2">
                <div className="min-w-0">
                  <p className="text-sm">{c.label}</p>
                  {c.note && <p className="text-xs text-warn">{c.note}</p>}
                </div>
                <button className="btn-secondary h-8" disabled={busy !== null} onClick={() => pick(c.code!)}>
                  {busy === c.code ? "Guardando…" : "Es este"}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <label htmlFor="pp-search" className="label">Buscar en el catálogo por nombre, código o código de barras</label>
      <input id="pp-search" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ej.: guantes nitrilo, PD102170, 7701234…" autoFocus />
      {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
      {results && (
        <ul className="mt-3 max-h-80 divide-y divide-line overflow-y-auto rounded-md border border-line">
          {results.length === 0 && <li className="px-3 py-3 text-sm text-ink-muted">Sin resultados en el catálogo cargado.</li>}
          {results.map((p) => (
            <li key={p.code} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2">
              <div className="min-w-0">
                <p className="text-sm">
                  <span className="font-mono">{p.code}</span> · {p.name}
                </p>
                <p className="text-xs text-ink-muted">
                  {p.barcode ? `Barras ${p.barcode} · ` : ""}Precio {money(p.sale_price_1)}
                  {!p.active && <span className="text-warn"> · Inactivo en Siigo</span>}
                </p>
              </div>
              <button className="btn-secondary h-8" disabled={busy !== null || !p.active} onClick={() => pick(p.code)}>
                {busy === p.code ? "Guardando…" : "Elegir"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}
