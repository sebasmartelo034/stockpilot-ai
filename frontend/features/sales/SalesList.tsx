"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { StatusPill } from "@/components/StatusPill";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { dateTime, money, SALE_STATUS_LABEL, SALE_STATUS_TONE } from "@/services/format";
import type { Paged } from "@/types/api";
import type { SaleSummary } from "@/types/sales";

export function SalesList({ statuses, emptyTitle, emptyText, search = false }: { statuses: string; emptyTitle: string; emptyText: React.ReactNode; search?: boolean }) {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [data, setData] = useState<Paged<SaleSummary> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setTerm(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    setPage(1);
  }, [term]);

  useEffect(() => {
    const qs = new URLSearchParams({ status: statuses, page: String(page), page_size: "25" });
    if (term) qs.set("q", term);
    api<Paged<SaleSummary>>(`/sales?${qs}`)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [statuses, page, term]);

  return (
    <>
      {search && (
        <div className="mb-4 max-w-md">
          <label htmlFor="sales-q" className="label">Buscar por cliente, documento o número del POS</label>
          <input id="sales-q" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ej.: FV-4-118, Mary, 1067939941" />
        </div>
      )}
      {error ? (
        <ErrorNote>{error}</ErrorNote>
      ) : !data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty title={term ? "Sin resultados" : emptyTitle}>{term ? "Prueba con otro dato." : emptyText}</Empty>
      ) : (
        <section className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
                <tr>
                  <th className="px-5 py-2.5">Cliente</th>
                  <th className="px-5 py-2.5 text-right">Productos</th>
                  <th className="px-5 py-2.5 text-right">Total</th>
                  <th className="px-5 py-2.5">Estado</th>
                  <th className="px-5 py-2.5">Documento POS</th>
                  <th className="px-5 py-2.5">Preparada</th>
                  <th className="px-5 py-2.5"><span className="sr-only">Abrir</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.results.map((s) => (
                  <tr key={s.id} className="cursor-pointer hover:bg-surface/60" onClick={() => router.push(`/ventas/venta?id=${s.id}`)}>
                    <td className="px-5 py-3">
                      <Link href={`/ventas/venta?id=${s.id}`} className="font-medium text-ink hover:text-pilot hover:underline">
                        {s.customer_name ?? "Cliente por definir"}
                      </Link>
                      {s.customer_id_number && <div className="font-mono text-xs text-ink-muted">{s.customer_id_number}</div>}
                    </td>
                    <td className="num px-5 py-3 text-right">{s.lines}</td>
                    <td className="num px-5 py-3 text-right">{money(s.total)}</td>
                    <td className="px-5 py-3">
                      <StatusPill tone={SALE_STATUS_TONE[s.status]}>{SALE_STATUS_LABEL[s.status]}</StatusPill>
                    </td>
                    <td className="px-5 py-3 font-mono">{s.pos_document_number ?? "—"}</td>
                    <td className="num px-5 py-3 text-ink-muted">{dateTime(s.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <Link href={`/ventas/venta?id=${s.id}`} className="btn-secondary h-8" onClick={(e) => e.stopPropagation()}>
                        {["registrada", "cancelada"].includes(s.status) ? "Ver" : "Continuar"}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={page} total={data.total} pageSize={25} onPage={setPage} />
        </section>
      )}
    </>
  );
}
