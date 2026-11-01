"use client";

import { FormEvent, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ErrorNote, Loading } from "@/components/ui";
import { useUser } from "@/hooks/sessionContext";
import { api, ApiError, put } from "@/services/api";
import type { AppSettings } from "@/types/api";

export default function SettingsPage() {
  const user = useUser();
  const [s, setS] = useState<AppSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    api<AppSettings>("/settings").then(setS).catch((e: ApiError) => setError(e.message));
  }, []);

  if (error && !s) return <ErrorNote>{error}</ErrorNote>;
  if (!s) return <Loading />;
  const disabled = user.role !== "admin";

  async function save(label: string, fn: () => Promise<AppSettings>) {
    setError(null);
    setSaved(null);
    try {
      setS(await fn());
      setSaved(label);
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  return (
    <>
      <PageHeader title="Configuración" description={disabled ? "Solo un administrador puede cambiar la configuración." : "Reglas que usa StockPilot para identificar productos, calcular costos y sugerir precios."} />
      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {saved && <p className="mb-4 rounded-md bg-ok-50 px-4 py-2 text-sm text-ok">{saved} guardado.</p>}

      <section className="panel mb-6 px-5 py-4 text-sm">
        <h2 className="mb-2 font-semibold">Lectura de PDF y fotos</h2>
        {s.ai_configured ? (
          <p><StatusPill tone="ok">Configurada</StatusPill> <span className="ml-2 text-ink-muted">Modelo: {s.ai_model}</span></p>
        ) : (
          <p className="text-ink-muted">
            <StatusPill tone="warn">Sin configurar</StatusPill>{" "}
            Los XML y ZIP de factura electrónica funcionan sin esto. Para leer PDF y fotos, define ANTHROPIC_API_KEY en el archivo .env del servidor y reinicia.
          </p>
        )}
      </section>

      <PricingRuleForm s={s} disabled={disabled} onSave={(body) => save("Regla de precios", () => put<AppSettings>("/settings/pricing-rule", body))} />
      <GeneralForm s={s} disabled={disabled} onSave={(body) => save("Configuración", () => put<AppSettings>("/settings", body))} />
    </>
  );
}

function PricingRuleForm({ s, disabled, onSave }: { s: AppSettings; disabled: boolean; onSave: (b: Record<string, string>) => void }) {
  const r = s.pricing_rule;
  const [mode, setMode] = useState<"margin" | "markup">(r?.mode ?? "margin");
  const [percent, setPercent] = useState(r?.percent ?? "");
  const [rounding, setRounding] = useState(r?.rounding_step ?? "100");
  const [maxVar, setMaxVar] = useState(r?.max_cost_variation_pct ?? "10");
  const example = Number(percent) > 0 && Number(percent) < 100 ? (mode === "margin" ? 10000 / (1 - Number(percent) / 100) : 10000 * (1 + Number(percent) / 100)) : null;

  return (
    <form
      className="panel mb-6 px-5 py-4"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        onSave({ mode, percent, rounding_step: rounding, max_cost_variation_pct: maxVar });
      }}
    >
      <h2 className="font-semibold">Regla de precio de venta sugerido</h2>
      <p className="mt-1 max-w-2xl text-sm text-ink-muted">
        Margen bruto: precio = costo ÷ (1 − margen). Recargo: precio = costo × (1 + recargo). Un margen del 30 % equivale a un recargo del 42,86 %.
      </p>
      <fieldset disabled={disabled} className="mt-4 grid gap-4 md:grid-cols-4">
        <div>
          <label className="label" htmlFor="pr-mode">Tipo</label>
          <select id="pr-mode" className="field" value={mode} onChange={(e) => setMode(e.target.value as "margin" | "markup")}>
            <option value="margin">Margen bruto</option>
            <option value="markup">Recargo sobre costo</option>
          </select>
        </div>
        <div>
          <label className="label" htmlFor="pr-pct">Porcentaje</label>
          <input id="pr-pct" className="field num" inputMode="decimal" value={percent} onChange={(e) => setPercent(e.target.value)} placeholder="Ej.: 30" required />
        </div>
        <div>
          <label className="label" htmlFor="pr-round">Redondear a múltiplos de ($)</label>
          <input id="pr-round" className="field num" inputMode="decimal" value={rounding} onChange={(e) => setRounding(e.target.value)} placeholder="Ej.: 100" />
        </div>
        <div>
          <label className="label" htmlFor="pr-var">Preguntar si el costo cambia más de (%)</label>
          <input id="pr-var" className="field num" inputMode="decimal" value={maxVar} onChange={(e) => setMaxVar(e.target.value)} placeholder="Ej.: 10" />
        </div>
      </fieldset>
      {example && (
        <p className="mt-3 text-sm text-ink-muted">
          Ejemplo: con costo de $10.000 el precio sugerido sería ${Math.round(example).toLocaleString("es-CO")} antes de redondear.
        </p>
      )}
      {!disabled && <button className="btn-primary mt-4" type="submit">Guardar regla</button>}
    </form>
  );
}

function GeneralForm({ s, disabled, onSave }: { s: AppSettings; disabled: boolean; onSave: (b: Record<string, unknown>) => void }) {
  const [high, setHigh] = useState(String(s.matching.high));
  const [medium, setMedium] = useState(String(s.matching.medium));
  const [vatIsCost, setVatIsCost] = useState(s.costs.vat_is_cost);
  const [prefix, setPrefix] = useState(s.new_products.code_prefix);
  const [inventory, setInventory] = useState(s.new_products.inventory_control);

  return (
    <form
      className="panel px-5 py-4"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        onSave({
          matching: { high: Number(high), medium: Number(medium), ambiguity_gap: s.matching.ambiguity_gap },
          costs: { vat_is_cost: vatIsCost },
          new_products: { code_prefix: prefix, category: s.new_products.category, inventory_control: inventory },
        });
      }}
    >
      <h2 className="font-semibold">Identificación de productos y costos</h2>
      <fieldset disabled={disabled} className="mt-4 space-y-5">
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label" htmlFor="m-high">Similitud mínima para proponer (alta)</label>
            <input id="m-high" className="field num" inputMode="decimal" value={high} onChange={(e) => setHigh(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="m-med">Similitud mínima para preguntar (media)</label>
            <input id="m-med" className="field num" inputMode="decimal" value={medium} onChange={(e) => setMedium(e.target.value)} />
          </div>
          <p className="text-xs text-ink-muted md:col-span-2">
            Valores entre 0,50 y 0,99. Por debajo de «media» el producto se trata como desconocido. Aunque el nombre se parezca, una
            diferencia de talla, presentación, concentración, medida o referencia nunca se asocia automáticamente.
          </p>
        </div>
        <label className="flex max-w-2xl items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1" checked={vatIsCost} onChange={(e) => setVatIsCost(e.target.checked)} />
          <span>
            <strong>El IVA de las compras es parte del costo.</strong> Márcalo si la empresa no es responsable de IVA (no lo descuenta). Si lo
            descuenta, déjalo sin marcar. Confírmalo con tu contador.
          </span>
        </label>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label" htmlFor="np-prefix">Prefijo para códigos de productos nuevos</label>
            <input id="np-prefix" className="field font-mono" value={prefix} onChange={(e) => setPrefix(e.target.value)} maxLength={10} />
            <p className="mt-1 text-xs text-ink-muted">Se sugiere el siguiente número libre (p. ej. PD102163).</p>
          </div>
          <div>
            <label className="label" htmlFor="np-inv">Productos nuevos controlan inventario</label>
            <select id="np-inv" className="field" value={inventory} onChange={(e) => setInventory(e.target.value as "SI" | "NO")}>
              <option value="SI">Sí</option>
              <option value="NO">No</option>
            </select>
          </div>
        </div>
      </fieldset>
      {!disabled && <button className="btn-primary mt-5" type="submit">Guardar configuración</button>}
    </form>
  );
}
