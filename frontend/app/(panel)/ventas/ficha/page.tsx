"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ErrorNote, Loading } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { dateTime, money, qty } from "@/services/format";
import type { SaleDetail } from "@/types/sales";

/** Ficha de caja: lo que el cajero digita en el POS de Siigo. Solo existe para ventas aprobadas. */
function Slip() {
  const id = useSearchParams().get("id");
  const [sale, setSale] = useState<SaleDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (id) api<SaleDetail>(`/sales/${id}`).then(setSale).catch((e: ApiError) => setError(e.message));
  }, [id]);

  if (!id) return <ErrorNote>Falta el identificador de la venta.</ErrorNote>;
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!sale) return <Loading />;
  if (sale.status !== "aprobada" && sale.status !== "registrada") {
    return (
      <ErrorNote>
        La ficha de caja se genera cuando la venta está aprobada. <Link href={`/ventas/venta?id=${sale.id}`} className="underline">Volver a la venta</Link>
      </ErrorNote>
    );
  }
  const c = sale.customer_snapshot!;

  return (
    <article className="mx-auto max-w-3xl bg-white p-6 text-sm print:p-0">
      <div className="no-print mb-6 flex flex-wrap justify-between gap-2">
        <Link href={`/ventas/venta?id=${sale.id}`} className="btn-secondary">Volver a la venta</Link>
        <button className="btn-primary" onClick={() => window.print()}>Imprimir</button>
      </div>

      <header className="mb-4 border-b border-ink pb-3">
        <h1 className="text-xl font-bold">Ficha de caja · Punto Del Diabetico</h1>
        <p className="text-ink-muted">
          Aprobada {dateTime(sale.approved_at)} · Ref. StockPilot <span className="font-mono">{sale.id.slice(0, 8).toUpperCase()}</span>
          {sale.pos_document_number && <> · Registrada como <span className="font-mono font-semibold text-ink">{sale.pos_document_number}</span></>}
        </p>
      </header>

      <section className="mb-4">
        <h2 className="font-semibold">1. Cliente</h2>
        <p>
          {c.is_final_consumer ? "Consumidor Final (222222222222)" : <>{c.name} · <span className="font-mono">{c.id_type} {c.id_number}{c.check_digit ? `-${c.check_digit}` : ""}</span></>}
        </p>
        {!c.is_final_consumer && (c.phone || c.email || c.address) && (
          <p className="text-ink-muted">{[c.phone, c.email, c.address, c.city].filter(Boolean).join(" · ")}</p>
        )}
        {c.source === "local" && !c.is_final_consumer && <p className="text-warn">Cliente creado en StockPilot: si el POS no lo encuentra, créalo con estos datos.</p>}
      </section>

      <section className="mb-4">
        <h2 className="mb-1 font-semibold">2. Productos (buscar por código en el POS)</h2>
        <table className="w-full border-collapse">
          <thead>
            <tr className="border-b border-ink text-left text-xs">
              <th className="py-1 pr-2">Código</th>
              <th className="py-1 pr-2">Producto</th>
              <th className="py-1 pr-2 text-right">Cant.</th>
              <th className="py-1 pr-2 text-right">Precio unit.</th>
              <th className="py-1 pr-2 text-right">Desc.</th>
              <th className="py-1 text-right">Total</th>
            </tr>
          </thead>
          <tbody>
            {sale.lines.map((l) => (
              <tr key={l.id} className="border-b border-line align-top">
                <td className="py-1.5 pr-2 font-mono font-semibold">{l.siigo_code}</td>
                <td className="py-1.5 pr-2">
                  {l.product_name}
                  {l.price_overridden && <div className="text-xs">Precio especial autorizado: {l.price_reason}</div>}
                </td>
                <td className="num py-1.5 pr-2 text-right">{qty(l.quantity)}</td>
                <td className="num py-1.5 pr-2 text-right">{money(l.unit_price)}</td>
                <td className="num py-1.5 pr-2 text-right">{Number(l.discount_pct) ? `${qty(l.discount_pct)} %` : "—"}</td>
                <td className="num py-1.5 text-right">{money(l.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-1 text-xs text-ink-muted">Precios con IVA incluido. Si el POS muestra un precio distinto para algún código, detente y revisa antes de facturar.</p>
      </section>

      <section className="mb-4 grid gap-4 sm:grid-cols-2">
        <div>
          <h2 className="mb-1 font-semibold">3. Pagos</h2>
          <ul>
            {sale.payments.map((p, i) => (
              <li key={i} className="flex justify-between gap-4">
                <span>{p.method}{p.reference ? ` (ref. ${p.reference})` : ""}</span>
                <span className="num">{money(p.amount)}</span>
              </li>
            ))}
          </ul>
          {sale.change_due !== null && Number(sale.change_due) > 0 && (
            <p className="mt-1 flex justify-between font-semibold"><span>Cambio</span><span className="num">{money(sale.change_due)}</span></p>
          )}
        </div>
        <div>
          <h2 className="mb-1 font-semibold">4. Verificar en el POS</h2>
          <dl>
          <div className="flex justify-between"><dt>Base</dt><dd className="num">{money(sale.subtotal)}</dd></div>
          <div className="flex justify-between"><dt>IVA</dt><dd className="num">{money(sale.vat_total)}</dd></div>
          <div className="flex justify-between"><dt>Descuentos</dt><dd className="num">{money(sale.discount_total)}</dd></div>
          <div className="flex justify-between border-t border-ink pt-1 text-base font-bold"><dt>Total</dt><dd className="num">{money(sale.total)}</dd></div>
          </dl>
        </div>
      </section>

      {sale.notes && <p className="mb-4"><span className="font-semibold">Observaciones:</span> {sale.notes}</p>}

      <footer className="border-t border-line pt-3 text-xs text-ink-muted">
        5. Al terminar, escribe en StockPilot el número del documento del POS (p. ej. FV-4-118). Hasta entonces esta venta no figura como registrada.
      </footer>
    </article>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Slip />
    </Suspense>
  );
}
