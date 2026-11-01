"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { Empty, ErrorNote, Loading } from "@/components/ui";
import { useUser } from "@/hooks/sessionContext";
import { api, apiDownload, ApiError, post } from "@/services/api";
import { money, pct } from "@/services/format";
import type { AppSettings, ExportFile, PriceChange } from "@/types/api";

export default function PricesPage() {
  const user = useUser();
  const [items, setItems] = useState<PriceChange[] | null>(null);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [exported, setExported] = useState<ExportFile[] | null>(null);

  const load = useCallback(() => {
    api<{ results: PriceChange[] }>("/prices?status=suggested,approved").then((r) => setItems(r.results)).catch((e: ApiError) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
    api<AppSettings>("/settings").then(setSettings).catch(() => undefined);
  }, [load]);

  async function decide(p: PriceChange, action: "approve" | "dismiss" | "reset") {
    setBusy(p.id);
    setError(null);
    try {
      const updated = await post<PriceChange>(`/prices/${p.id}/decision`, { action, price: action === "approve" ? prices[p.id] || p.suggested_price : undefined });
      setItems((prev) => (action === "dismiss" ? prev!.filter((x) => x.id !== p.id) : prev!.map((x) => (x.id === p.id ? updated : x))));
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  }

  async function exportApproved() {
    setBusy("export");
    setError(null);
    try {
      const r = await post<{ exports: ExportFile[] }>("/prices/export");
      setExported(r.exports);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  }

  const approvedCount = items?.filter((i) => i.status === "approved").length ?? 0;
  const isAdmin = user.role === "admin";
  const rule = settings?.pricing_rule;

  return (
    <>
      <PageHeader
        title="Actualización de precios"
        description="Cuando cambia el costo de un producto, StockPilot propone un precio de venta. Nada cambia en Siigo hasta que apruebes, descargues el archivo y lo importes."
        actions={
          isAdmin && (
            <button className="btn-primary" disabled={approvedCount === 0 || busy !== null} onClick={exportApproved}>
              {busy === "export" ? "Generando…" : `Generar archivo para Siigo (${approvedCount})`}
            </button>
          )
        }
      />

      <p className="mb-6 text-sm text-ink-muted">
        {rule ? (
          <>
            Regla actual: {rule.mode === "margin" ? "margen bruto" : "recargo sobre costo"} de {rule.percent} %
            {rule.rounding_step ? `, redondeo hacia arriba a múltiplos de ${money(rule.rounding_step)}` : ""}.{" "}
          </>
        ) : (
          <>No hay regla de precios: verás el costo nuevo, pero no un precio sugerido. </>
        )}
        <Link href="/configuracion" className="text-pilot hover:underline">Cambiar regla</Link>
      </p>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {exported && (
        <div className="mb-6 rounded-md bg-ok-50 px-4 py-3 text-sm text-ok">
          <p className="font-semibold">Archivo listo. Impórtalo en Siigo: Productos → Crear / Importar → Importación de productos y servicios → Paso 2.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {exported.map((f) => (
              <button key={f.id} className="btn-secondary h-8" onClick={() => apiDownload(`/exports/${f.id}/download`, f.filename)}>
                Descargar {f.filename}
              </button>
            ))}
          </div>
          <p className="mt-2">El archivo solo cambia «Precio de venta 1»; el resto de cada producto se copia tal como está en tu catálogo. Después de importarlo, vuelve a cargar el catálogo en Productos.</p>
        </div>
      )}

      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <Empty title="No hay cambios de precio por decidir">Aparecen aquí cuando registras en Siigo una compra cuyo costo cambió frente a la compra anterior.</Empty>
      ) : (
        <section className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
              <tr>
                <th className="px-4 py-2.5">Producto</th>
                <th className="px-4 py-2.5 text-right">Costo anterior</th>
                <th className="px-4 py-2.5 text-right">Costo nuevo</th>
                <th className="px-4 py-2.5 text-right">Variación</th>
                <th className="px-4 py-2.5 text-right">Precio actual (margen)</th>
                <th className="px-4 py-2.5 text-right">Sugerido (margen)</th>
                <th className="px-4 py-2.5">Nuevo precio</th>
                <th className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line align-top">
              {items.map((p) => {
                const variation = p.cost_variation_pct ? Number(p.cost_variation_pct) : null;
                return (
                  <tr key={p.id}>
                    <td className="max-w-xs px-4 py-3">
                      <span className="font-mono">{p.siigo_code}</span> · {p.product_name}
                      {p.invoice_id && <div><Link href={`/factura?id=${p.invoice_id}`} className="text-xs text-pilot hover:underline">Ver factura</Link></div>}
                    </td>
                    <td className="num px-4 py-3 text-right">{money(p.previous_cost)}</td>
                    <td className="num px-4 py-3 text-right">{money(p.new_cost)}</td>
                    <td className={`num px-4 py-3 text-right font-semibold ${variation && variation > 0 ? "text-danger" : "text-ok"}`}>{pct(p.cost_variation_pct)}</td>
                    <td className="num px-4 py-3 text-right">
                      {money(p.current_price)}
                      <div className="text-xs text-ink-muted">{p.current_margin_pct ? `${p.current_margin_pct} %` : "—"}</div>
                    </td>
                    <td className="num px-4 py-3 text-right">
                      {money(p.suggested_price)}
                      <div className="text-xs text-ink-muted">{p.suggested_margin_pct ? `${p.suggested_margin_pct} %` : "—"}</div>
                    </td>
                    <td className="px-4 py-3">
                      {p.status === "approved" ? (
                        <StatusPill tone="ok">Aprobado: {money(p.approved_price)}</StatusPill>
                      ) : (
                        <>
                          <label htmlFor={`price-${p.id}`} className="sr-only">Nuevo precio para {p.product_name}</label>
                          <input
                            id={`price-${p.id}`}
                            className="field num h-9 w-32"
                            inputMode="decimal"
                            placeholder={p.suggested_price ?? "Precio"}
                            value={prices[p.id] ?? ""}
                            onChange={(e) => setPrices({ ...prices, [p.id]: e.target.value })}
                            disabled={!isAdmin}
                          />
                        </>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {isAdmin && (
                        <div className="flex flex-col items-end gap-1 text-sm">
                          {p.status === "approved" ? (
                            <button className="text-pilot hover:underline" disabled={busy !== null} onClick={() => decide(p, "reset")}>Deshacer</button>
                          ) : (
                            <>
                              <button className="font-semibold text-pilot hover:underline" disabled={busy !== null || (!prices[p.id] && !p.suggested_price)} onClick={() => decide(p, "approve")}>
                                Aprobar
                              </button>
                              <button className="text-ink-muted hover:underline" disabled={busy !== null} onClick={() => decide(p, "dismiss")}>Conservar precio actual</button>
                            </>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
