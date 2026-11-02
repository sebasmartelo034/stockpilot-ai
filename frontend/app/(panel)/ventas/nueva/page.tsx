"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ErrorNote } from "@/components/ui";
import { ProductPicker } from "@/features/invoice/ProductPicker";
import { CustomerPicker, type CustomerChoice } from "@/features/sales/CustomerPicker";
import { PaymentRows } from "@/features/sales/PaymentRows";
import { api, ApiError, post } from "@/services/api";
import { money, newKey, toApiNumber } from "@/services/format";
import type { CatalogProduct, Paged } from "@/types/api";
import type { Customer, SaleDetail, SalesConfig } from "@/types/sales";

const EXAMPLE = `cliente CC 1067939941 Mary Cruz Estrada
2 tiras accu-chek guide x 50
1 glucómetro accu-chek guide
3 gasas estériles 10x10 con 5% de descuento
pago efectivo 100.000, nequi 150.000`;

type FormLine = { key: string; code: string; name: string; price: string | null; quantity: string; discount: string };
type FormPay = { key: string; method: string; amount: string; reference: string };

export default function NewSalePage() {
  const router = useRouter();
  const [mode, setMode] = useState<"texto" | "formulario">("texto");
  const [config, setConfig] = useState<SalesConfig | null>(null);
  const [idemKey, setIdemKey] = useState(newKey);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Formulario asistido
  const [customer, setCustomer] = useState<{ id?: string; final?: boolean; label: string } | null>(null);
  const [pickCustomer, setPickCustomer] = useState(false);
  const [lines, setLines] = useState<FormLine[]>([]);
  const [pickProduct, setPickProduct] = useState(false);
  const [pays, setPays] = useState<FormPay[]>([]);
  const [notes, setNotes] = useState("");

  useEffect(() => {
    api<SalesConfig>("/sales/config")
      .then((c) => {
        setConfig(c);
        setPays([{ key: newKey(), method: c.payment_methods[0] ?? "", amount: "", reference: "" }]);
      })
      .catch((e: ApiError) => setError(e.message));
  }, []);

  async function submit(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      const sale = await post<SaleDetail>("/sales", { ...body, idempotency_key: idemKey });
      router.push(`/ventas/venta?id=${sale.id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
      // Un error de validación no consumió la clave; uno del servidor sí pudo: se renueva para el siguiente intento.
      if ((e as ApiError).status >= 500) setIdemKey(newKey());
    }
  }

  async function chooseCustomer(choice: CustomerChoice, label: string) {
    if (choice.new) {
      const c = await post<Customer>("/customers", choice.new);
      setCustomer({ id: c.id, label: `${c.name} · ${c.id_type} ${c.id_number}` });
    } else if (choice.final_consumer) {
      setCustomer({ final: true, label: "Consumidor Final" });
    } else {
      setCustomer({ id: choice.customer_id, label });
    }
    setPickCustomer(false);
  }

  async function addProduct(code: string) {
    const r = await api<Paged<CatalogProduct>>(`/catalog/products?q=${encodeURIComponent(code)}&page_size=5`);
    const p = r.results.find((x) => x.code === code);
    setLines((ls) => [...ls, { key: newKey(), code, name: p?.name ?? code, price: p?.sale_price_1 ?? null, quantity: "1", discount: "" }]);
    setPickProduct(false);
  }

  const setLine = (key: string, patch: Partial<FormLine>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const setPay = (key: string, patch: Partial<FormPay>) => setPays((ps) => ps.map((p) => (p.key === key ? { ...p, ...patch } : p)));

  function submitForm() {
    submit({
      mode: "formulario",
      customer_id: customer?.id ?? null,
      final_consumer: !!customer?.final,
      lines: lines.map((l) => ({ code: l.code, quantity: toApiNumber(l.quantity), discount_pct: toApiNumber(l.discount) })),
      payments: pays.filter((p) => p.method).map((p) => ({ method: p.method, amount: toApiNumber(p.amount), reference: p.reference.trim() || null })),
      notes: notes.trim() || null,
    });
  }

  return (
    <>
      <PageHeader
        title="Nueva venta"
        description="Describe la venta o arma el pedido. StockPilot identifica cliente y productos, calcula con los precios del catálogo de Siigo y te pregunta lo que no esté claro. Nada se registra hasta que apruebes y confirmes el número del POS."
      />

      <div role="tablist" aria-label="Modalidad" className="mb-5 inline-flex rounded-md border border-line bg-white p-1">
        {(["texto", "formulario"] as const).map((m) => (
          <button
            key={m}
            role="tab"
            aria-selected={mode === m}
            onClick={() => setMode(m)}
            className={`rounded px-4 py-1.5 text-sm font-semibold ${mode === m ? "bg-pilot text-white" : "text-ink-muted hover:text-ink"}`}
          >
            {m === "texto" ? "Escribir la venta" : "Formulario asistido"}
          </button>
        ))}
      </div>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}

      {mode === "texto" ? (
        <section className="panel p-5">
          <label htmlFor="sale-text" className="label">¿Qué se vendió?</label>
          <textarea
            id="sale-text"
            className="field h-48 py-2 font-mono text-sm"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={EXAMPLE}
            maxLength={4000}
          />
          <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
            <div className="max-w-2xl text-xs text-ink-muted">
              <p>
                Una idea por renglón: el cliente (tipo y número de documento, o “consumidor final”), cada producto con su cantidad al inicio,
                descuentos (“con 5% de descuento”), precio si es distinto (“a 85.000”) y los pagos (“pago efectivo 50.000, nequi 100.000”).
              </p>
              <p className="mt-1">
                {config?.ai_enabled
                  ? "Se interpreta con IA (Claude). La IA solo transcribe: los productos y precios salen del catálogo."
                  : "Sin clave de IA configurada: se interpreta con reglas. Sigue el formato del ejemplo."}
              </p>
            </div>
            <div className="flex gap-2">
              {!text && <button className="btn-secondary" onClick={() => setText(EXAMPLE)}>Ver ejemplo</button>}
              <button className="btn-primary" disabled={busy || text.trim().length < 3} onClick={() => submit({ mode: "texto", text })}>
                {busy ? "Interpretando…" : "Preparar venta"}
              </button>
            </div>
          </div>
        </section>
      ) : (
        <div className="space-y-5">
          <section className="panel p-5">
            <h2 className="mb-3 font-semibold">Cliente</h2>
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-sm">{customer ? customer.label : <span className="text-ink-muted">Sin elegir</span>}</p>
              <button className="btn-secondary h-8" onClick={() => setPickCustomer(true)}>{customer ? "Cambiar" : "Elegir cliente"}</button>
            </div>
          </section>

          <section className="panel overflow-hidden">
            <header className="flex items-center justify-between border-b border-line px-5 py-3">
              <h2 className="font-semibold">Productos</h2>
              <button className="btn-secondary h-8" onClick={() => setPickProduct(true)} disabled={lines.length >= 100}>Agregar producto</button>
            </header>
            {lines.length === 0 ? (
              <p className="px-5 py-6 text-sm text-ink-muted">Agrega los productos buscándolos en el catálogo de Siigo.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
                    <tr>
                      <th className="px-5 py-2">Producto</th>
                      <th className="px-3 py-2">Precio catálogo</th>
                      <th className="px-3 py-2">Cantidad</th>
                      <th className="px-3 py-2">Descuento %</th>
                      <th className="px-3 py-2"><span className="sr-only">Quitar</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {lines.map((l) => (
                      <tr key={l.key}>
                        <td className="px-5 py-2"><span className="font-mono text-xs text-ink-muted">{l.code}</span><div>{l.name}</div></td>
                        <td className="num px-3 py-2">{money(l.price)}</td>
                        <td className="px-3 py-2"><input aria-label={`Cantidad de ${l.name}`} className="field h-9 w-24" inputMode="decimal" value={l.quantity} onChange={(e) => setLine(l.key, { quantity: e.target.value })} /></td>
                        <td className="px-3 py-2"><input aria-label={`Descuento de ${l.name}`} className="field h-9 w-20" inputMode="decimal" value={l.discount} placeholder="0" onChange={(e) => setLine(l.key, { discount: e.target.value })} /></td>
                        <td className="px-3 py-2 text-right"><button className="text-sm text-danger hover:underline" onClick={() => setLines((ls) => ls.filter((x) => x.key !== l.key))}>Quitar</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">Pagos</h2>
              <button className="btn-secondary h-8" disabled={pays.length >= 6 || !config} onClick={() => setPays((ps) => [...ps, { key: newKey(), method: config?.payment_methods[0] ?? "", amount: "", reference: "" }])}>Agregar medio</button>
            </div>
            <PaymentRows pays={pays} methods={config?.payment_methods ?? []} onChange={setPay} onRemove={(k) => setPays((ps) => ps.filter((p) => p.key !== k))} />
            <p className="mt-2 text-xs text-ink-muted">Con un solo medio de pago puedes dejar el monto vacío: se toma el total. En efectivo puedes escribir lo recibido y se calcula el cambio.</p>
          </section>

          <section className="panel p-5">
            <label htmlFor="sale-notes" className="label">Observaciones (opcional)</label>
            <input id="sale-notes" className="field" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={1000} />
          </section>

          <div className="flex justify-end">
            <button className="btn-primary" disabled={busy || lines.length === 0} onClick={submitForm}>{busy ? "Preparando…" : "Preparar venta"}</button>
          </div>
        </div>
      )}

      {pickCustomer && <CustomerPicker onChoose={chooseCustomer} onClose={() => setPickCustomer(false)} />}
      {pickProduct && (
        <ProductPicker title="Agregar producto" context="Busca el producto en el catálogo de Siigo." lineName="" candidates={[]} onPick={addProduct} onClose={() => setPickProduct(false)} />
      )}
    </>
  );
}
