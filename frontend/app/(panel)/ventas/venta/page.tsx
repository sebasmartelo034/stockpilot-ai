"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { StatusPill } from "@/components/StatusPill";
import { ErrorNote, Loading, Modal } from "@/components/ui";
import { ProductPicker } from "@/features/invoice/ProductPicker";
import { CustomerPicker, type CustomerChoice } from "@/features/sales/CustomerPicker";
import { PaymentRows } from "@/features/sales/PaymentRows";
import { useUser } from "@/hooks/sessionContext";
import { api, ApiError, patch, post, put } from "@/services/api";
import { dateTime, money, newKey, qty, SALE_STATUS_LABEL, SALE_STATUS_TONE, toApiNumber } from "@/services/format";
import type { Option } from "@/types/api";
import type { SaleDetail, SaleIssue, SaleLine, SalesConfig } from "@/types/sales";

type Dialog =
  | { kind: "customer" }
  | { kind: "product"; line: SaleLine }
  | { kind: "addProduct" }
  | { kind: "edit"; line: SaleLine; focus?: "quantity" | "price" | "vat" | "discount" }
  | { kind: "cancel" }
  | null;

type PayRow = { key: string; method: string; amount: string; reference: string };

function toRows(sale: SaleDetail, methods: string[]): PayRow[] {
  if (sale.payments.length === 0) return [{ key: newKey(), method: methods[0] ?? "", amount: "", reference: "" }];
  return sale.payments.map((p) => ({ key: newKey(), method: p.method ?? "", amount: p.auto || !p.amount ? "" : String(Number(p.amount)), reference: p.reference ?? "" }));
}

function SalePage() {
  const id = useSearchParams().get("id");
  const user = useUser();
  const [sale, setSale] = useState<SaleDetail | null>(null);
  const [config, setConfig] = useState<SalesConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [pays, setPays] = useState<PayRow[]>([]);
  const [paysDirty, setPaysDirty] = useState(false);
  const [newText, setNewText] = useState("");
  const [newQty, setNewQty] = useState("1");
  const [posNumber, setPosNumber] = useState("");
  const [otherPrefix, setOtherPrefix] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  const apply = useCallback((s: SaleDetail, methods?: string[]) => {
    setSale(s);
    setPays(toRows(s, methods ?? []));
    setPaysDirty(false);
  }, []);

  useEffect(() => {
    if (!id) return;
    Promise.all([api<SaleDetail>(`/sales/${id}`), api<SalesConfig>("/sales/config")])
      .then(([s, c]) => {
        setConfig(c);
        apply(s, c.payment_methods);
        setPosNumber(c.pos_prefix);
      })
      .catch((e: ApiError) => setError(e.message));
  }, [id, apply]);

  if (!id) return <ErrorNote>Falta el identificador de la venta.</ErrorNote>;
  if (error && !sale) return <ErrorNote>{error}</ErrorNote>;
  if (!sale || !config) return <Loading />;

  const base = `/sales/${sale.id}`;
  const editable = sale.status === "pendiente_informacion" || sale.status === "pendiente_aprobacion";
  const blocking = sale.issues.filter((i) => i.blocking);
  const notices = sale.issues.filter((i) => !i.blocking);
  const isAdmin = user.role === "admin";
  const methods = config.payment_methods;

  async function run(fn: () => Promise<SaleDetail>, after?: () => void) {
    setBusy(true);
    setError(null);
    try {
      const s = await fn();
      apply(s, methods);
      after?.();
    } catch (e) {
      setError((e as ApiError).message);
      throw e;
    } finally {
      setBusy(false);
    }
  }
  const quiet = (fn: () => Promise<SaleDetail>, after?: () => void) => run(fn, after).catch(() => undefined);

  const editLine = (line: SaleLine, body: Record<string, unknown>) => run(() => patch<SaleDetail>(`${base}/lines/${line.id}`, body), () => setDialog(null));

  async function chooseCustomer(choice: CustomerChoice) {
    await run(() => put<SaleDetail>(`${base}/customer`, choice), () => setDialog(null));
  }

  function savePayments() {
    quiet(() =>
      put<SaleDetail>(`${base}/payments`, {
        payments: pays.filter((p) => p.method).map((p) => ({ method: p.method, amount: toApiNumber(p.amount), reference: p.reference.trim() || null })),
      }),
    );
  }

  function addLine() {
    quiet(() => post<SaleDetail>(`${base}/lines`, { text: newText.trim(), quantity: toApiNumber(newQty) }), () => {
      setNewText("");
      setNewQty("1");
    });
  }

  function issueAction(i: SaleIssue) {
    const line = i.line_id ? sale!.lines.find((l) => l.id === i.line_id) : undefined;
    switch (i.code) {
      case "customer_missing":
      case "customer_not_found":
        return <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "customer" })}>Resolver cliente</button>;
      case "product_ambiguous":
      case "product_not_found":
      case "product_gone":
        return line && <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "product", line })}>Elegir producto</button>;
      case "product_confirm":
        return (
          line && (
            <span className="flex gap-2">
              <button className="btn-primary h-8" disabled={busy} onClick={() => quiet(() => patch<SaleDetail>(`${base}/lines/${line.id}`, { confirm: true }))}>Sí, es ese</button>
              <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "product", line })}>Elegir otro</button>
            </span>
          )
        );
      case "quantity_missing":
        return line && <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "edit", line, focus: "quantity" })}>Indicar cantidad</button>;
      case "price_missing":
        return line && <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "edit", line, focus: "price" })}>Escribir precio</button>;
      case "tax_unknown":
        return line && <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "edit", line, focus: "vat" })}>Indicar IVA</button>;
      case "price_differs":
        return (
          line && (
            <span className="flex flex-wrap gap-2">
              <button className="btn-secondary h-8" disabled={busy} onClick={() => quiet(() => patch<SaleDetail>(`${base}/lines/${line.id}`, { use_catalog_price: true }))}>Cobrar {money(line.unit_price)} (catálogo)</button>
              <button className="btn-secondary h-8" disabled={busy} onClick={() => quiet(() => patch<SaleDetail>(`${base}/lines/${line.id}`, { use_mentioned_price: true }))}>Cobrar {money(line.mentioned_price)}</button>
            </span>
          )
        );
      case "payment_missing":
      case "payment_method_unknown":
      case "payment_amount_missing":
      case "payment_mismatch":
        return <a href="#pagos" className="btn-secondary h-8">Ir a pagos</a>;
      default:
        return null;
    }
  }

  const candidatesOf = (line: SaleLine): Option[] =>
    line.match_candidates.map((c) => ({
      action: "select",
      code: c.code,
      label: `${c.code} · ${c.name}`,
      score: c.score,
      note: [...c.conflicts.map((x) => `No coincide: ${x}`), ...c.missing.map((x) => `Sin dato: ${x}`)].join(" · ") || undefined,
    }));

  const customer = sale.customer_snapshot ?? sale.customer;

  return (
    <>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm text-ink-muted">
            <Link href="/ventas/pendientes" className="hover:underline">Ventas</Link> · preparada {dateTime(sale.created_at)} ·{" "}
            {sale.source === "texto" ? (sale.interpreted_by === "ia" ? "escrita, interpretada con IA" : "escrita, interpretada con reglas") : "formulario"}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{customer?.name ?? "Venta sin cliente"}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusPill tone={SALE_STATUS_TONE[sale.status]}>{SALE_STATUS_LABEL[sale.status]}</StatusPill>
            {sale.pos_document_number && <span className="font-mono text-sm">POS {sale.pos_document_number}</span>}
          </div>
        </div>
        <div className="text-right">
          <p className="text-sm text-ink-muted">Total</p>
          <p className="num text-3xl font-bold">{money(sale.total)}</p>
        </div>
      </header>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}

      {sale.warnings.length > 0 && (
        <section className="mb-4 rounded-md border border-warn/30 bg-warn-50 px-4 py-3 text-sm text-warn">
          {sale.warnings.map((w) => <p key={w}>{w}</p>)}
        </section>
      )}

      {editable && blocking.length > 0 && (
        <section className="panel mb-5 overflow-hidden" aria-labelledby="q-title">
          <h2 id="q-title" className="border-b border-line bg-warn-50 px-5 py-3 font-semibold text-warn">
            {blocking.length === 1 ? "1 pregunta antes de aprobar" : `${blocking.length} preguntas antes de aprobar`}
          </h2>
          <ul className="divide-y divide-line">
            {blocking.map((i, n) => (
              <li key={`${i.code}-${i.line_id ?? n}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <p className="text-sm">{i.message}</p>
                {issueAction(i)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {editable && notices.length > 0 && (
        <ul className="mb-5 space-y-1 text-sm">
          {notices.map((i, n) => (
            <li key={`${i.code}-${i.line_id ?? n}`} className={i.admin ? "text-warn" : "text-ink-muted"}>
              {i.admin ? "Requiere administrador: " : "Nota: "}
              {i.message}
            </li>
          ))}
        </ul>
      )}

      {/* Cliente */}
      <section className="panel mb-5 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold">Cliente</h2>
            {customer ? (
              <p className="mt-1 text-sm">
                {customer.name} · <span className="font-mono">{customer.id_type} {customer.id_number}{customer.check_digit ? `-${customer.check_digit}` : ""}</span>
                {customer.phone && <> · {customer.phone}</>}
                {customer.source === "local" && !customer.is_final_consumer && <span className="text-warn"> · creado en StockPilot</span>}
              </p>
            ) : (
              <p className="mt-1 text-sm text-ink-muted">
                {sale.customer_hint.name || sale.customer_hint.id_number ? `Mencionado: ${[sale.customer_hint.id_type, sale.customer_hint.id_number, sale.customer_hint.name].filter(Boolean).join(" ")}` : "Sin definir"}
              </p>
            )}
          </div>
          {editable && <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "customer" })}>{customer ? "Cambiar" : "Elegir"}</button>}
        </div>
      </section>

      {/* Productos */}
      <section className="panel mb-5 overflow-hidden">
        <h2 className="border-b border-line px-5 py-3 font-semibold">Productos</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
              <tr>
                <th className="px-5 py-2">Producto</th>
                <th className="px-3 py-2 text-right">Cant.</th>
                <th className="px-3 py-2 text-right">Precio unit. (IVA incl.)</th>
                <th className="px-3 py-2 text-right">Desc.</th>
                <th className="px-3 py-2 text-right">IVA</th>
                <th className="px-3 py-2 text-right">Total</th>
                {editable && <th className="px-3 py-2"><span className="sr-only">Acciones</span></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {sale.lines.map((l) => (
                <tr key={l.id} className="align-top">
                  <td className="px-5 py-3">
                    {l.siigo_code ? (
                      <>
                        <span className="font-mono text-xs text-ink-muted">{l.siigo_code}</span>
                        <div className="font-medium">{l.product_name}</div>
                      </>
                    ) : (
                      <div className="font-medium text-warn">Producto por identificar</div>
                    )}
                    <div className="text-xs text-ink-muted">Escrito: «{l.requested_text}»{l.match_status === "proposed" && " · sugerido, falta confirmar"}</div>
                    {l.price_overridden && <div className="text-xs text-warn">Precio cambiado: {l.price_reason}</div>}
                  </td>
                  <td className="num px-3 py-3 text-right">{qty(l.quantity)}</td>
                  <td className="num px-3 py-3 text-right">
                    {money(l.unit_price)}
                    {l.catalog_price !== null && l.catalog_price_includes_vat === false && Number(l.vat_rate) > 0 && (
                      <div className="text-xs text-ink-muted">catálogo {money(l.catalog_price)} + IVA</div>
                    )}
                  </td>
                  <td className="num px-3 py-3 text-right">{Number(l.discount_pct) ? `${qty(l.discount_pct)} %` : "—"}</td>
                  <td className="num px-3 py-3 text-right" title={l.tax_label ?? ""}>{l.vat_rate === null ? "?" : `${qty(l.vat_rate)} %`}</td>
                  <td className="num px-3 py-3 text-right font-medium">{money(l.total)}</td>
                  {editable && (
                    <td className="whitespace-nowrap px-3 py-3 text-right">
                      <button className="text-pilot hover:underline" onClick={() => setDialog({ kind: "edit", line: l })}>Editar</button>
                      <button className="ml-3 text-pilot hover:underline" onClick={() => setDialog({ kind: "product", line: l })}>Producto</button>
                      <button className="ml-3 text-danger hover:underline" disabled={busy} onClick={() => quiet(() => api<SaleDetail>(`${base}/lines/${l.id}`, { method: "DELETE" }))}>Quitar</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {editable && (
          <div className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3">
            <div className="w-20">
              <label className="label" htmlFor="nl-q">Cant.</label>
              <input id="nl-q" className="field" inputMode="decimal" value={newQty} onChange={(e) => setNewQty(e.target.value)} />
            </div>
            <div className="min-w-[14rem] flex-1">
              <label className="label" htmlFor="nl-t">Agregar producto (como lo diría el cliente)</label>
              <input id="nl-t" className="field" value={newText} onChange={(e) => setNewText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && newText.trim() && addLine()} placeholder="Ej.: tiras accu-chek guide x 50" maxLength={500} />
            </div>
            <button className="btn-secondary" disabled={busy || !newText.trim()} onClick={addLine}>Agregar</button>
            <button className="btn-secondary" disabled={busy} onClick={() => setDialog({ kind: "addProduct" })}>Buscar en catálogo</button>
          </div>
        )}
      </section>

      <div className="mb-5 grid gap-5 lg:grid-cols-[1fr_20rem]">
        {/* Pagos */}
        <section id="pagos" className="panel p-5">
          <h2 className="mb-3 font-semibold">Pagos</h2>
          {editable ? (
            <>
              <PaymentRows
                pays={pays}
                methods={methods}
                onChange={(k, p) => { setPays((ps) => ps.map((x) => (x.key === k ? { ...x, ...p } : x))); setPaysDirty(true); }}
                onRemove={(k) => { setPays((ps) => ps.filter((x) => x.key !== k)); setPaysDirty(true); }}
              />
              {sale.payments.some((p) => !p.method && p.said) && (
                <p className="mt-2 text-sm text-warn">Se escribió «{sale.payments.find((p) => !p.method)?.said}»: elige el medio exacto.</p>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                <button className="btn-secondary h-8" disabled={pays.length >= 6} onClick={() => { setPays((ps) => [...ps, { key: newKey(), method: methods[0] ?? "", amount: "", reference: "" }]); setPaysDirty(true); }}>Agregar medio</button>
                <button className="btn-primary h-8" disabled={busy || !paysDirty} onClick={savePayments}>Guardar pagos</button>
              </div>
            </>
          ) : (
            <ul className="space-y-1 text-sm">
              {sale.payments.map((p, i) => (
                <li key={i} className="flex justify-between gap-4">
                  <span>{p.method}{p.reference ? ` · ref. ${p.reference}` : ""}</span>
                  <span className="num">{money(p.amount)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Totales */}
        <section className="panel p-5">
          <h2 className="mb-3 font-semibold">Totales</h2>
          <dl className="space-y-1 text-sm">
            <Row label="Base (sin IVA)" value={money(sale.subtotal)} />
            <Row label="IVA" value={money(sale.vat_total)} />
            <Row label="Descuentos aplicados" value={money(sale.discount_total)} />
            <Row label="Total a cobrar" value={money(sale.total)} strong />
            {sale.payment_check && <Row label="Pagado" value={money(sale.payment_check.paid)} />}
            {sale.change_due !== null && Number(sale.change_due) > 0 && <Row label="Cambio a devolver" value={money(sale.change_due)} strong />}
          </dl>
          <p className="mt-3 text-xs text-ink-muted">Precios del catálogo de Siigo cargado en StockPilot. Las existencias las confirma el POS.</p>
        </section>
      </div>

      {sale.notes && <p className="mb-5 text-sm"><span className="font-semibold">Observaciones:</span> {sale.notes}</p>}
      {sale.raw_text && (
        <details className="mb-5 text-sm">
          <summary className="cursor-pointer text-ink-muted">Texto original</summary>
          <pre className="mt-2 whitespace-pre-wrap rounded-md bg-white p-3 font-mono text-xs">{sale.raw_text}</pre>
        </details>
      )}

      {/* Acciones por estado */}
      {editable && (
        <section className="panel flex flex-wrap items-center justify-between gap-3 p-5">
          <p className="text-sm text-ink-muted">
            {blocking.length > 0
              ? "Resuelve las preguntas para poder aprobar."
              : sale.requires_admin && !isAdmin
                ? "Esta venta tiene precios cambiados o descuentos sobre el límite: la debe aprobar un administrador."
                : "Revisa cliente, productos, cantidades, precios y pagos. Al aprobar se genera la ficha de caja."}
          </p>
          <div className="flex gap-2">
            <button className="btn-secondary" onClick={() => setDialog({ kind: "cancel" })}>Cancelar venta</button>
            <button
              className="btn-primary"
              disabled={busy || sale.status !== "pendiente_aprobacion" || paysDirty || (sale.requires_admin && !isAdmin)}
              title={paysDirty ? "Guarda los pagos primero" : undefined}
              onClick={() => quiet(() => post<SaleDetail>(`${base}/approve`))}
            >
              Aprobar venta
            </button>
          </div>
        </section>
      )}

      {sale.status === "aprobada" && (
        <section className="panel p-5">
          <h2 className="font-semibold">Registrar en el POS de Siigo</h2>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
            <li>
              Abre la <Link href={`/ventas/ficha?id=${sale.id}`} target="_blank" className="text-pilot underline">ficha de caja</Link> e imprímela o tenla a la vista.
            </li>
            <li>En el POS de Siigo, factura al cliente los productos (por código), cantidades, descuentos y pagos tal como aparecen en la ficha.</li>
            <li>Verifica que el total del POS sea {money(sale.total)}. Si es distinto, no lo registres aquí: reabre la venta y corrige.</li>
            <li>Escribe aquí el número del documento que generó el POS.</li>
          </ol>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <div>
              <label className="label" htmlFor="pos-number">Número del documento en el POS</label>
              <input id="pos-number" className="field w-48 font-mono uppercase" value={posNumber} onChange={(e) => setPosNumber(e.target.value)} placeholder={`${config.pos_prefix}118`} maxLength={40} />
            </div>
            <label className="mb-2 flex items-center gap-2 text-sm">
              <input type="checkbox" checked={otherPrefix} onChange={(e) => setOtherPrefix(e.target.checked)} />
              El número no empieza por {config.pos_prefix || "el prefijo configurado"}
            </label>
            <button
              className="btn-primary"
              disabled={busy || posNumber.trim().length < 2 || posNumber.trim().toUpperCase() === config.pos_prefix.toUpperCase()}
              onClick={() => quiet(() => post<SaleDetail>(`${base}/register`, { pos_document_number: posNumber, allow_other_prefix: otherPrefix }))}
            >
              Confirmar registro
            </button>
          </div>
          <div className="mt-4 flex gap-2 border-t border-line pt-4">
            <button className="btn-secondary h-8" disabled={busy} onClick={() => quiet(() => post<SaleDetail>(`${base}/reopen`))}>Reabrir para corregir</button>
            <button className="btn-secondary h-8" onClick={() => setDialog({ kind: "cancel" })}>Cancelar venta</button>
          </div>
        </section>
      )}

      {sale.status === "registrada" && (
        <section className="panel p-5 text-sm">
          <p>
            Registrada en el POS como <span className="font-mono font-semibold">{sale.pos_document_number}</span> el {dateTime(sale.registered_at)}.{" "}
            <Link href={`/ventas/ficha?id=${sale.id}`} target="_blank" className="text-pilot underline">Ver ficha</Link>
          </p>
          <p className="mt-1 text-ink-muted">Para anularla, hazlo en Siigo con una nota crédito; StockPilot conserva este registro.</p>
        </section>
      )}

      {sale.status === "cancelada" && (
        <section className="panel p-5 text-sm">
          <p>Venta cancelada en StockPilot. Motivo: {sale.cancelled_reason}</p>
        </section>
      )}

      {dialog?.kind === "customer" && <CustomerPicker hint={sale.customer_hint} onChoose={chooseCustomer} onClose={() => setDialog(null)} />}
      {dialog?.kind === "product" && (
        <ProductPicker
          context="Producto escrito en la venta:"
          lineName={dialog.line.requested_text}
          candidates={candidatesOf(dialog.line)}
          onPick={(code) => editLine(dialog.line, { code })}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "addProduct" && (
        <ProductPicker
          title="Agregar producto"
          context="Busca el producto en el catálogo de Siigo."
          lineName=""
          candidates={[]}
          onPick={(code) => run(() => post<SaleDetail>(`${base}/lines`, { code, quantity: toApiNumber(newQty) }), () => setDialog(null))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "edit" && <LineEditor line={dialog.line} focus={dialog.focus} maxDiscount={config.max_discount_pct} busy={busy} onSave={(b) => editLine(dialog.line, b)} onClose={() => setDialog(null)} />}
      {dialog?.kind === "cancel" && (
        <Modal
          title="Cancelar venta"
          onClose={() => setDialog(null)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setDialog(null)}>Volver</button>
              <button className="btn-primary" disabled={busy || cancelReason.trim().length < 3} onClick={() => quiet(() => post<SaleDetail>(`${base}/cancel`, { reason: cancelReason }), () => setDialog(null))}>
                Cancelar venta
              </button>
            </>
          }
        >
          <p className="mb-3 text-sm text-ink-muted">Solo cancela la venta en StockPilot. Si ya la facturaste en el POS, no la canceles: registra el número.</p>
          <label className="label" htmlFor="cancel-reason">Motivo</label>
          <input id="cancel-reason" className="field" value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} maxLength={500} autoFocus />
        </Modal>
      )}
    </>
  );
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-4 ${strong ? "font-semibold" : ""}`}>
      <dt>{label}</dt>
      <dd className="num">{value}</dd>
    </div>
  );
}

function LineEditor({
  line,
  focus,
  maxDiscount,
  busy,
  onSave,
  onClose,
}: {
  line: SaleLine;
  focus?: "quantity" | "price" | "vat" | "discount";
  maxDiscount: number;
  busy: boolean;
  onSave: (body: Record<string, unknown>) => Promise<void>;
  onClose: () => void;
}) {
  const [quantity, setQuantity] = useState(line.quantity ?? "");
  const [discount, setDiscount] = useState(line.discount_pct === "0" ? "" : line.discount_pct);
  const [price, setPrice] = useState(line.price_overridden && line.unit_price ? String(Number(line.unit_price)) : "");
  const [reason, setReason] = useState(line.price_reason ?? "");
  const [vat, setVat] = useState(line.tax_label?.startsWith("Manual") || line.vat_rate === null ? (line.vat_rate ?? "") : "");
  const [error, setError] = useState<string | null>(null);

  async function save() {
    const body: Record<string, unknown> = {};
    if (quantity !== (line.quantity ?? "")) body.quantity = toApiNumber(quantity);
    const disc = toApiNumber(discount) ?? "0";
    if (Number(disc) !== Number(line.discount_pct)) body.discount_pct = disc;
    if (vat !== "" && vat !== line.vat_rate) body.vat_rate = vat;
    if (price.trim()) {
      body.unit_price = toApiNumber(price);
      body.price_reason = reason;
    } else if (line.price_overridden) {
      body.use_catalog_price = true;
    }
    if (Object.keys(body).length === 0) return onClose();
    setError(null);
    try {
      await onSave(body);
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  return (
    <Modal
      title={`Línea ${line.line_no}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn-secondary" onClick={onClose}>Cancelar</button>
          <button className="btn-primary" disabled={busy || (price.trim() !== "" && reason.trim().length < 3)} onClick={save}>Guardar</button>
        </>
      }
    >
      <p className="mb-4 text-sm">{line.product_name ?? line.requested_text}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="le-q">Cantidad</label>
          <input id="le-q" className="field" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} autoFocus={focus === "quantity" || !focus} />
        </div>
        <div>
          <label className="label" htmlFor="le-d">Descuento % (máx. sin administrador: {maxDiscount} %)</label>
          <input id="le-d" className="field" inputMode="decimal" value={discount} placeholder="0" onChange={(e) => setDiscount(e.target.value)} autoFocus={focus === "discount"} />
        </div>
        <div>
          <label className="label" htmlFor="le-p">Precio unitario con IVA (vacío = catálogo)</label>
          <input id="le-p" className="field" inputMode="decimal" value={price} placeholder={line.catalog_price ? `Catálogo: ${money(line.unit_price)}` : "Sin precio en catálogo"} onChange={(e) => setPrice(e.target.value)} autoFocus={focus === "price"} />
        </div>
        <div>
          <label className="label" htmlFor="le-v">IVA {line.vat_rate !== null && !line.tax_label?.startsWith("Manual") ? `(catálogo: ${line.vat_rate} %)` : ""}</label>
          <select id="le-v" className="field" value={vat} onChange={(e) => setVat(e.target.value)} autoFocus={focus === "vat"}>
            <option value="">{line.vat_rate === null ? "Elegir…" : "Según catálogo"}</option>
            <option value="0">0 % (excluido o exento)</option>
            <option value="5">5 %</option>
            <option value="19">19 %</option>
          </select>
        </div>
        {price.trim() !== "" && (
          <div className="sm:col-span-2">
            <label className="label" htmlFor="le-r">Motivo del cambio de precio</label>
            <input id="le-r" className="field" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="Ej.: precio acordado con el cliente" />
            {line.catalog_price && <p className="mt-1 text-xs text-warn">Un precio distinto al del catálogo lo aprueba un administrador.</p>}
          </div>
        )}
      </div>
      {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
    </Modal>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <SalePage />
    </Suspense>
  );
}
