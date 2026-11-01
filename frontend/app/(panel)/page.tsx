"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { api, ApiError } from "@/services/api";
import { actionLabel, dateTime } from "@/services/format";
import type { Dashboard } from "@/types/api";

function Metric({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="px-5 py-4">
      <dt className="text-sm text-ink-muted">{label}</dt>
      <dd className="num mt-1 text-2xl font-bold">{value.toLocaleString("es-CO")}</dd>
      {hint && <p className="mt-0.5 text-xs text-ink-muted">{hint}</p>}
    </div>
  );
}

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Dashboard>("/dashboard").then(setData).catch((e: ApiError) => setError(e.message));
  }, []);

  if (error) return <p role="alert" className="panel p-5 text-sm text-danger">{error}</p>;
  if (!data) return <p className="text-sm text-ink-muted">Cargando indicadores…</p>;

  const s = data.siigo;
  const siigoTone = !s.configured ? "neutral" : s.last_test_ok ? "ok" : s.last_test_ok === false ? "danger" : "warn";
  const siigoText = !s.configured
    ? "Sin configurar"
    : s.last_test_ok
      ? "Conectado"
      : s.last_test_ok === false
        ? "Error de conexión"
        : "Sin probar";
  const empty = data.invoices.total === 0;

  return (
    <>
      <PageHeader title="Dashboard" description="Estado de las facturas de compra y de la conexión con Siigo Nube." />

      <section className="panel mb-6 flex flex-wrap items-center justify-between gap-4 px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="font-semibold">Siigo Nube</span>
          <StatusPill tone={siigoTone}>{siigoText}</StatusPill>
          {s.last_test_at && <span className="text-sm text-ink-muted">Última prueba: {dateTime(s.last_test_at)}</span>}
        </div>
        {!s.last_test_ok && (
          <Link href="/siigo" className="btn-secondary">
            {s.configured ? "Revisar conexión" : "Configurar conexión"}
          </Link>
        )}
      </section>

      <dl className="panel grid grid-cols-2 divide-line md:grid-cols-6 md:divide-x [&>*:nth-child(n+3)]:border-t [&>*:nth-child(n+3)]:border-line md:[&>*:nth-child(n+3)]:border-t-0">
        <Metric label="Procesadas" value={data.invoices.processed} hint="Registradas en Siigo" />
        <Metric label="Pendientes" value={data.invoices.pending} />
        <Metric label="Aprobadas" value={data.invoices.approved} />
        <Metric label="Productos identificados" value={data.products.identified} />
        <Metric label="Productos desconocidos" value={data.products.unknown} />
        <Metric label="Cambios de costo" value={data.cost_changes} />
      </dl>

      {empty && (
        <p className="mt-4 text-sm text-ink-muted">
          Todavía no hay facturas. Los indicadores se llenarán cuando cargues y proceses la primera (disponible en la fase 3).
        </p>
      )}

      <section className="mt-8">
        <h2 className="mb-3 text-lg font-semibold">Últimas operaciones</h2>
        {data.recent_operations.length === 0 ? (
          <p className="panel px-5 py-6 text-sm text-ink-muted">Aún no hay operaciones registradas.</p>
        ) : (
          <ol className="panel divide-y divide-line">
            {data.recent_operations.map((op) => (
              <li key={op.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
                <span>{actionLabel(op.action)}</span>
                <time className="num text-ink-muted" dateTime={op.created_at}>{dateTime(op.created_at)}</time>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}
