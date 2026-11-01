"use client";

import { StatusPill, type Tone } from "@/components/StatusPill";
import { money, pct, qty } from "@/services/format";
import type { Line } from "@/types/api";

const MATCH: Record<string, { label: string; tone: Tone }> = {
  confirmed: { label: "Confirmado", tone: "ok" },
  proposed: { label: "Propuesto", tone: "info" },
  unknown: { label: "Sin identificar", tone: "danger" },
  pending: { label: "Sin identificar", tone: "neutral" },
  create_new: { label: "Producto nuevo", tone: "warn" },
  excluded: { label: "No se registra", tone: "neutral" },
};

const LEVEL: Record<string, string> = { exact: "exacta", high: "alta", medium: "media", low: "baja" };
const METHOD: Record<string, string> = {
  mapping: "correspondencia guardada",
  barcode: "código de barras",
  code: "código",
  name: "nombre",
  manual: "elegido por ti",
};

export type LineAction = "pick" | "confirm" | "create_new" | "exclude" | "reset" | "edit";

export function LinesTable({ lines, editable, onAction }: { lines: Line[]; editable: boolean; onAction: (l: Line, a: LineAction) => void }) {
  return (
    <section className="panel overflow-hidden">
      <header className="border-b border-line px-5 py-3">
        <h2 className="font-semibold">Productos de la factura</h2>
      </header>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
            <tr>
              <th className="px-4 py-2.5">N°</th>
              <th className="px-4 py-2.5">En la factura</th>
              <th className="px-4 py-2.5 text-right">Cant.</th>
              <th className="px-4 py-2.5 text-right">Valor unit.</th>
              <th className="px-4 py-2.5 text-right">IVA</th>
              <th className="px-4 py-2.5 text-right">Total</th>
              <th className="px-4 py-2.5">Producto en Siigo</th>
              <th className="px-4 py-2.5 text-right">Costo anterior → nuevo</th>
              {editable && <th className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-line align-top">
            {lines.map((l) => {
              const m = MATCH[l.match_status];
              const variation = l.cost_variation_pct ? Number(l.cost_variation_pct) : null;
              return (
                <tr key={l.id} className={l.match_status === "excluded" ? "text-ink-muted line-through decoration-ink-muted/40" : ""}>
                  <td className="num px-4 py-3">{l.line_no}</td>
                  <td className="max-w-xs px-4 py-3">
                    <p>{l.name}</p>
                    <p className="font-mono text-xs text-ink-muted">
                      {[l.supplier_code && `Ref ${l.supplier_code}`, l.barcode && `Barras ${l.barcode}`].filter(Boolean).join(" · ")}
                    </p>
                    {(l.attributes?.lot || l.attributes?.expiry_date || l.attributes?.invima) && (
                      <p className="text-xs text-ink-muted">
                        {[l.attributes.lot && `Lote ${l.attributes.lot}`, l.attributes.expiry_date && `Vence ${l.attributes.expiry_date}`, l.attributes.invima && `INVIMA ${l.attributes.invima}`]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    )}
                  </td>
                  <td className="num px-4 py-3 text-right">{qty(l.quantity)}</td>
                  <td className="num px-4 py-3 text-right">
                    {money(l.unit_price)}
                    {l.discount && Number(l.discount) > 0 && <div className="text-xs text-ink-muted">Desc. {money(l.discount)}</div>}
                  </td>
                  <td className="num px-4 py-3 text-right">{l.vat_rate ? `${qty(l.vat_rate)} %` : "—"}</td>
                  <td className="num px-4 py-3 text-right">{money(l.total ?? l.subtotal)}</td>
                  <td className="max-w-xs px-4 py-3">
                    <StatusPill tone={m.tone}>{m.label}</StatusPill>
                    {l.siigo_code && (
                      <p className="mt-1">
                        <span className="font-mono">{l.siigo_code}</span> · {l.siigo_name}
                      </p>
                    )}
                    {l.match_level && l.match_status !== "excluded" && l.match_status !== "create_new" && l.match_method && (
                      <p className="text-xs text-ink-muted">
                        Por {METHOD[l.match_method] ?? l.match_method}
                        {l.match_method !== "manual" && `, coincidencia ${LEVEL[l.match_level]}`}
                      </p>
                    )}
                  </td>
                  <td className="num px-4 py-3 text-right">
                    {l.unit_cost ? (
                      <>
                        <span className="text-ink-muted">{money(l.previous_cost)}</span> → {money(l.unit_cost)}
                        {variation !== null && (
                          <div className={`text-xs font-semibold ${variation > 0 ? "text-danger" : variation < 0 ? "text-ok" : "text-ink-muted"}`}>{pct(variation)}</div>
                        )}
                        {!l.previous_cost && l.match_status !== "excluded" && <div className="text-xs text-ink-muted">Primera compra registrada</div>}
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  {editable && (
                    <td className="px-4 py-3">
                      <div className="flex flex-col items-end gap-1 text-sm">
                        {l.match_status === "proposed" && (
                          <button className="font-semibold text-pilot hover:underline" onClick={() => onAction(l, "confirm")}>Confirmar</button>
                        )}
                        {l.match_status !== "excluded" && (
                          <button className="text-pilot hover:underline" onClick={() => onAction(l, "pick")}>{l.siigo_code ? "Cambiar producto" : "Elegir producto"}</button>
                        )}
                        {l.match_status !== "excluded" && (
                          <button className="text-pilot hover:underline" onClick={() => onAction(l, "create_new")}>{l.match_status === "create_new" ? "Editar producto nuevo" : "Es producto nuevo"}</button>
                        )}
                        <button className="text-pilot hover:underline" onClick={() => onAction(l, "edit")}>Corregir datos</button>
                        {l.match_status === "excluded" ? (
                          <button className="text-pilot hover:underline" onClick={() => onAction(l, "reset")}>Volver a incluir</button>
                        ) : (
                          <button className="text-danger hover:underline" onClick={() => onAction(l, "exclude")}>No registrar</button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
