"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { StatusPill } from "@/components/StatusPill";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { dateOnly, dateTime, money, SOURCE_LABEL, STATUS_LABEL, STATUS_TONE } from "@/services/format";
import type { InvoiceSummary, Paged } from "@/types/api";

export function InvoiceList({ statuses, emptyTitle, emptyText }: { statuses: string; emptyTitle: string; emptyText: React.ReactNode }) {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Paged<InvoiceSummary> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Paged<InvoiceSummary>>(`/invoices?status=${statuses}&page=${page}&page_size=25`)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [statuses, page]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <Loading />;
  if (data.results.length === 0) return <Empty title={emptyTitle}>{emptyText}</Empty>;

  return (
    <section className="panel overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
            <tr>
              <th className="px-5 py-2.5">Proveedor</th>
              <th className="px-5 py-2.5">Factura</th>
              <th className="px-5 py-2.5">Fecha</th>
              <th className="px-5 py-2.5 text-right">Total</th>
              <th className="px-5 py-2.5">Origen</th>
              <th className="px-5 py-2.5">Estado</th>
              <th className="px-5 py-2.5">Cargada</th>
              <th className="px-5 py-2.5"><span className="sr-only">Abrir</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {data.results.map((i) => (
              <tr key={i.id} className="cursor-pointer hover:bg-surface/60" onClick={() => router.push(`/factura?id=${i.id}`)}>
                <td className="px-5 py-3">
                  <Link href={`/factura?id=${i.id}`} className="font-medium text-ink hover:text-pilot hover:underline">
                    {i.supplier_name ?? "Sin leer todavía"}
                  </Link>
                  {i.supplier_nit && <div className="font-mono text-xs text-ink-muted">NIT {i.supplier_nit}</div>}
                </td>
                <td className="px-5 py-3 font-mono">{i.invoice_number ?? "—"}</td>
                <td className="num px-5 py-3">{dateOnly(i.issue_date)}</td>
                <td className="num px-5 py-3 text-right">{money(i.total)}</td>
                <td className="px-5 py-3">{SOURCE_LABEL[i.source_kind]}</td>
                <td className="px-5 py-3">
                  <StatusPill tone={STATUS_TONE[i.status]}>{STATUS_LABEL[i.status]}</StatusPill>
                  {i.siigo_document_ref && <div className="mt-1 font-mono text-xs text-ink-muted">Siigo {i.siigo_document_ref}</div>}
                </td>
                <td className="num px-5 py-3 text-ink-muted">{dateTime(i.created_at)}</td>
                <td className="px-5 py-3 text-right">
                  <Link href={`/factura?id=${i.id}`} className="btn-secondary h-8" onClick={(e) => e.stopPropagation()}>
                    {["registered", "rejected"].includes(i.status) ? "Ver" : "Continuar"}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={page} total={data.total} pageSize={25} onPage={setPage} />
    </section>
  );
}
