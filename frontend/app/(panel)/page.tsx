"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ErrorNote, Loading } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import { actionLabel, dateTime } from "@/services/format";
import type { Dashboard } from "@/types/api";

function Metric({ label, value, href }: { label: string; value: number; href?: string }) {
  const body = (
    <>
      <dt className="text-sm text-ink-muted">{label}</dt>
      <dd className="num mt-1 text-2xl font-bold">{value.toLocaleString("es-CO")}</dd>
    </>
  );
  return href ? (
    <Link href={href} className="block bg-white px-5 py-4 hover:bg-surface">
      {body}
    </Link>
  ) : (
    <div className="bg-white px-5 py-4">{body}</div>
  );
}

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Dashboard>("/dashboard").then(setData).catch((e: ApiError) => setError(e.message));
  }, []);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <Loading label="Cargando indicadores…" />;

  const setup = [
    { done: data.catalog.loaded, text: "Cargar el catálogo de productos exportado de Siigo", href: "/productos" },
    { done: data.ai_configured, text: "Configurar la lectura de PDF y fotos (ANTHROPIC_API_KEY en el servidor)", href: "/configuracion" },
  ].filter((s) => !s.done);

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Estado de tus facturas de compra y de lo que falta pasar a Siigo."
        actions={<Link href="/nueva" className="btn-primary">Cargar factura</Link>}
      />

      {setup.length > 0 && (
        <section className="panel mb-6 px-5 py-4">
          <h2 className="font-semibold">Para empezar</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {setup.map((s) => (
              <li key={s.text}>
                <Link href={s.href} className="text-pilot underline-offset-4 hover:underline">{s.text}</Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel mb-6 flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4 text-sm">
        <span className="font-semibold">Catálogo de Siigo</span>
        {data.catalog.loaded ? (
          <>
            <StatusPill tone="ok">{data.catalog.product_count.toLocaleString("es-CO")} productos</StatusPill>
            <span className="text-ink-muted">Actualizado: {dateTime(data.catalog.imported_at)}</span>
          </>
        ) : (
          <StatusPill tone="warn">Sin cargar</StatusPill>
        )}
        {data.files_pending_import > 0 && (
          <Link href="/siigo" className="ml-auto font-semibold text-warn underline-offset-4 hover:underline">
            {data.files_pending_import} archivo(s) por importar en Siigo
          </Link>
        )}
      </section>

      <h2 className="mb-2 text-sm font-semibold text-ink-muted">Ventas</h2>
      <dl className="mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-4">
        <Metric label="Con información pendiente" value={data.sales.needs_info} href="/ventas/pendientes" />
        <Metric label="Por aprobar" value={data.sales.to_approve} href="/ventas/pendientes" />
        <Metric label="Aprobadas, por registrar en el POS" value={data.sales.to_register} href="/ventas/pendientes" />
        <Metric label="Registradas en el POS" value={data.sales.registered} href="/ventas/historial" />
      </dl>

      <h2 className="mb-2 text-sm font-semibold text-ink-muted">Compras</h2>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-4">
        <Metric label="Registradas en Siigo" value={data.invoices.registered} href="/procesadas" />
        <Metric label="Pendientes" value={data.invoices.pending} href="/pendientes" />
        <Metric label="Con dudas" value={data.invoices.needs_review} href="/pendientes" />
        <Metric label="Aprobadas sin registrar" value={data.invoices.approved} href="/procesadas" />
        <Metric label="Productos identificados" value={data.products.identified} />
        <Metric label="Productos desconocidos" value={data.products.unknown} />
        <Metric label="Cambios de costo detectados" value={data.cost_changes} />
        <Metric label="Precios por decidir" value={data.prices_pending} href="/precios" />
      </dl>

      {data.invoices.total === 0 && (
        <p className="mt-4 text-sm text-ink-muted">Todavía no hay facturas. Los indicadores se llenan cuando cargues y proceses la primera.</p>
      )}

      <section className="mt-8">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Últimas operaciones</h2>
          <Link href="/historial" className="text-sm text-pilot hover:underline">Ver historial</Link>
        </div>
        {data.recent_operations.length === 0 ? (
          <p className="panel px-5 py-6 text-sm text-ink-muted">Aún no hay operaciones registradas.</p>
        ) : (
          <ol className="panel divide-y divide-line">
            {data.recent_operations.map((op) => (
              <li key={op.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
                <span>
                  {op.entity_type === "invoice" && op.entity_id ? (
                    <Link href={`/factura?id=${op.entity_id}`} className="hover:text-pilot hover:underline">{actionLabel(op.action)}</Link>
                  ) : op.entity_type === "sale" && op.entity_id ? (
                    <Link href={`/ventas/venta?id=${op.entity_id}`} className="hover:text-pilot hover:underline">{actionLabel(op.action)}</Link>
                  ) : (
                    actionLabel(op.action)
                  )}
                  {op.user && <span className="text-ink-muted"> · {op.user}</span>}
                </span>
                <time className="num text-ink-muted" dateTime={op.created_at}>{dateTime(op.created_at)}</time>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}
