"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { actionLabel, dateTime } from "@/services/format";
import type { AuditEntry, Paged } from "@/types/api";

export default function HistoryPage() {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Paged<AuditEntry> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Paged<AuditEntry>>(`/history?page=${page}`).then(setData).catch((e: ApiError) => setError(e.message));
  }, [page]);

  return (
    <>
      <PageHeader title="Historial de operaciones" description="Registro de auditoría de todo lo que se hace en StockPilot. No se puede editar ni borrar." />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty title="Sin operaciones todavía" />
      ) : (
        <section className="panel overflow-hidden">
          <ol className="divide-y divide-line">
            {data.results.map((a) => (
              <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 px-5 py-3 text-sm">
                <div>
                  {a.entity_type === "invoice" && a.entity_id ? (
                    <Link href={`/factura?id=${a.entity_id}`} className="font-medium hover:text-pilot hover:underline">{actionLabel(a.action)}</Link>
                  ) : a.entity_type === "sale" && a.entity_id ? (
                    <Link href={`/ventas/venta?id=${a.entity_id}`} className="font-medium hover:text-pilot hover:underline">{actionLabel(a.action)}</Link>
                  ) : (
                    <span className="font-medium">{actionLabel(a.action)}</span>
                  )}
                  <span className="text-ink-muted"> · {a.user ?? "Sistema"}</span>
                  {Object.keys(a.details ?? {}).length > 0 && (
                    <p className="mt-0.5 font-mono text-xs text-ink-muted">
                      {Object.entries(a.details).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ").slice(0, 300)}
                    </p>
                  )}
                </div>
                <time className="num text-ink-muted" dateTime={a.created_at}>{dateTime(a.created_at)}</time>
              </li>
            ))}
          </ol>
          <Pager page={page} total={data.total} pageSize={50} onPage={setPage} />
        </section>
      )}
    </>
  );
}
