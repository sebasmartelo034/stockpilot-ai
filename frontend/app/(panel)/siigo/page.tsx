"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { Empty, ErrorNote, Loading } from "@/components/ui";
import { api, apiDownload, ApiError, post } from "@/services/api";
import { dateTime, EXPORT_LABEL } from "@/services/format";
import type { CatalogInfo, ExportFile, Paged } from "@/types/api";

export default function SiigoPage() {
  const [catalog, setCatalog] = useState<CatalogInfo | null>(null);
  const [files, setFiles] = useState<ExportFile[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<CatalogInfo>("/catalog").then(setCatalog).catch((e: ApiError) => setError(e.message));
    api<Paged<ExportFile>>("/exports").then((r) => setFiles(r.results)).catch((e: ApiError) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function mark(f: ExportFile) {
    try {
      const u = await post<ExportFile>(`/exports/${f.id}/mark-imported`);
      setFiles((prev) => prev!.map((x) => (x.id === f.id ? u : x)));
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  return (
    <>
      <PageHeader
        title="Conexión con Siigo"
        description="Tu plan de Siigo (POS Esencial) no incluye API, así que StockPilot se conecta por archivos: lee el catálogo que exportas de Siigo y te entrega archivos listos para importar allá."
      />

      <section className="panel mb-6">
        <h2 className="border-b border-line px-5 py-3 font-semibold">Cómo fluye la información</h2>
        <div className="grid gap-px bg-line text-sm md:grid-cols-2">
          <div className="bg-white px-5 py-4">
            <h3 className="font-semibold">De Siigo a StockPilot</h3>
            <p className="mt-1 text-ink-muted">Plantilla de productos existentes (Excel). La cargas en Productos cada vez que cambies productos o precios en Siigo.</p>
            <p className="mt-2">
              {catalog === null ? "…" : catalog.loaded ? (
                <><StatusPill tone="ok">Catálogo al día del {dateTime(catalog.imported_at)}</StatusPill></>
              ) : (
                <Link href="/productos" className="font-semibold text-pilot hover:underline">Cargar catálogo</Link>
              )}
            </p>
          </div>
          <div className="bg-white px-5 py-4">
            <h3 className="font-semibold">De StockPilot a Siigo</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-ink-muted">
              <li>Productos nuevos y precios: Excel con la plantilla oficial de Siigo (máx. 500 filas por archivo).</li>
              <li>Compras: guía línea por línea para «Importa una Compra o Gasto desde XML o ZIP».</li>
            </ul>
          </div>
        </div>
      </section>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      <h2 className="mb-3 text-lg font-semibold">Archivos generados</h2>
      {files === null ? (
        <Loading />
      ) : files.length === 0 ? (
        <Empty title="Aún no hay archivos">Se generan al aprobar una factura o al exportar precios aprobados.</Empty>
      ) : (
        <section className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
              <tr>
                <th className="px-5 py-2.5">Archivo</th>
                <th className="px-5 py-2.5">Tipo</th>
                <th className="px-5 py-2.5 text-right">Filas</th>
                <th className="px-5 py-2.5">Generado</th>
                <th className="px-5 py-2.5">En Siigo</th>
                <th className="px-5 py-2.5"><span className="sr-only">Acciones</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {files.map((f) => (
                <tr key={f.id}>
                  <td className="px-5 py-2.5 font-mono text-xs">
                    {f.filename}
                    {f.invoice_id && <div><Link href={`/factura?id=${f.invoice_id}`} className="font-sans text-pilot hover:underline">Ver factura</Link></div>}
                  </td>
                  <td className="px-5 py-2.5">{EXPORT_LABEL[f.kind]}</td>
                  <td className="num px-5 py-2.5 text-right">{f.rows}</td>
                  <td className="num px-5 py-2.5 text-ink-muted">{dateTime(f.created_at)}</td>
                  <td className="px-5 py-2.5">
                    {f.kind === "association_guide" ? (
                      <span className="text-ink-muted">Guía (no se importa)</span>
                    ) : f.imported_at ? (
                      <StatusPill tone="ok">Importado</StatusPill>
                    ) : (
                      <StatusPill tone="warn">Pendiente</StatusPill>
                    )}
                  </td>
                  <td className="px-5 py-2.5 text-right">
                    <div className="flex flex-col items-end gap-1">
                      <button className="text-pilot hover:underline" onClick={() => apiDownload(`/exports/${f.id}/download`, f.filename).catch((e: ApiError) => setError(e.message))}>Descargar</button>
                      {f.kind !== "association_guide" && !f.imported_at && (
                        <button className="text-ink-muted hover:underline" onClick={() => mark(f)}>Ya lo importé</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
