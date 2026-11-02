"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ErrorNote, Loading } from "@/components/ui";
import { useUser } from "@/hooks/sessionContext";
import { api, ApiError, put } from "@/services/api";
import type { SalesConfig } from "@/types/sales";

export default function SalesConfigPage() {
  const user = useUser();
  const isAdmin = user.role === "admin";
  const [cfg, setCfg] = useState<SalesConfig | null>(null);
  const [methods, setMethods] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<SalesConfig>("/sales/config")
      .then((c) => {
        setCfg(c);
        setMethods(c.payment_methods.join("\n"));
      })
      .catch((e: ApiError) => setError(e.message));
  }, []);

  if (!cfg) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  async function save() {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const out = await put<SalesConfig>("/sales/config", {
        pos_prefix: cfg!.pos_prefix,
        max_discount_pct: Number(cfg!.max_discount_pct),
        price_column: Number(cfg!.price_column),
        payment_methods: methods.split("\n").map((m) => m.trim()).filter(Boolean),
      });
      setCfg({ ...cfg!, ...out });
      setMethods(out.payment_methods.join("\n"));
      setSaved(true);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Configuración de ventas" description="Reglas que aplica StockPilot al preparar una venta. Solo un administrador las cambia." />
      <section className="panel max-w-2xl space-y-5 p-5">
        <div>
          <label className="label" htmlFor="sc-prefix">Prefijo de los documentos del POS</label>
          <input id="sc-prefix" className="field w-40 font-mono uppercase" value={cfg.pos_prefix} disabled={!isAdmin} onChange={(e) => setCfg({ ...cfg, pos_prefix: e.target.value })} maxLength={15} />
          <p className="mt-1 text-xs text-ink-muted">En tu Siigo las ventas salen como FV-4-117, FV-4-118… Sirve para detectar números mal escritos al registrar.</p>
        </div>
        <div>
          <label className="label" htmlFor="sc-disc">Descuento máximo sin administrador (%)</label>
          <input id="sc-disc" className="field w-32" type="number" min={0} max={100} step="0.5" value={cfg.max_discount_pct} disabled={!isAdmin} onChange={(e) => setCfg({ ...cfg, max_discount_pct: Number(e.target.value) })} />
          <p className="mt-1 text-xs text-ink-muted">Un descuento mayor, o un precio distinto al del catálogo, solo lo aprueba un administrador.</p>
        </div>
        <div>
          <label className="label" htmlFor="sc-col">Lista de precios de Siigo que se usa para vender</label>
          <select id="sc-col" className="field w-56" value={cfg.price_column} disabled={!isAdmin} onChange={(e) => setCfg({ ...cfg, price_column: Number(e.target.value) })}>
            {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>Precio de venta {n}</option>
            ))}
          </select>
          <p className="mt-1 text-xs text-ink-muted">Se toma del catálogo de productos que cargaste desde Siigo.</p>
        </div>
        <div>
          <label className="label" htmlFor="sc-methods">Medios de pago (uno por renglón, con el mismo nombre del POS)</label>
          <textarea id="sc-methods" className="field h-40 py-2" value={methods} disabled={!isAdmin} onChange={(e) => setMethods(e.target.value)} />
        </div>
        <p className="text-sm text-ink-muted">
          Interpretación de texto: {cfg.ai_enabled ? "con IA (Claude)." : "con reglas (no hay clave de IA configurada)."} Las existencias no se verifican en StockPilot: el POS las controla.
        </p>
        {error && <ErrorNote>{error}</ErrorNote>}
        {saved && <p role="status" className="text-sm text-ok">Configuración guardada.</p>}
        {isAdmin && <button className="btn-primary" disabled={busy} onClick={save}>{busy ? "Guardando…" : "Guardar"}</button>}
      </section>
    </>
  );
}
