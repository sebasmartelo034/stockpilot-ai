"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { api, apiUpload, ApiError } from "@/services/api";
import { dateTime, money } from "@/services/format";
import type { CatalogInfo, CatalogProduct, Paged } from "@/types/api";

type Mapping = { id: string; supplier_nit: string; supplier_code: string | null; supplier_description: string; siigo_code: string; confirmed_at: string };

export default function ProductsPage() {
  const [info, setInfo] = useState<CatalogInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<{ product_count: number; warnings: string[] } | null>(null);
  const [tab, setTab] = useState<"catalog" | "mappings">("catalog");
  const input = useRef<HTMLInputElement>(null);

  const loadInfo = useCallback(() => api<CatalogInfo>("/catalog").then(setInfo).catch((e: ApiError) => setError(e.message)), []);
  useEffect(() => {
    loadInfo();
  }, [loadInfo]);

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await apiUpload<{ product_count: number; warnings: string[] }>("/catalog/import", file));
      await loadInfo();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Productos"
        description="Tu catálogo de Siigo dentro de StockPilot. Se usa para identificar los productos de cada factura."
        actions={
          <>
            <button className="btn-primary" disabled={uploading} onClick={() => input.current?.click()}>
              {uploading ? "Cargando catálogo…" : info?.loaded ? "Actualizar catálogo" : "Cargar catálogo"}
            </button>
            <input
              ref={input}
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className="sr-only"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) upload(f);
                e.target.value = "";
              }}
            />
          </>
        }
      />

      <details className="panel mb-6 px-5 py-4 text-sm" open={info !== null && !info.loaded}>
        <summary className="cursor-pointer font-semibold">Cómo descargar el catálogo desde Siigo</summary>
        <ol className="mt-3 list-decimal space-y-1 pl-5 text-ink-muted">
          <li>En Siigo Nube abre <strong>Productos y servicios</strong>.</li>
          <li>Pulsa <strong>Crear / Importar</strong> → <strong>Importación de productos y servicios</strong>.</li>
          <li>En el Paso 1 pulsa <strong>Descargar plantilla para modificar los productos existentes</strong>.</li>
          <li>En «Grupo de inventario» elige <strong>Todos</strong>, deja <strong>todos los campos marcados</strong> y pulsa Descargar plantilla.</li>
          <li>Carga aquí ese archivo .xlsx sin modificarlo. Repite esto cada vez que crees o cambies productos en Siigo.</li>
        </ol>
      </details>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {result && (
        <div className="mb-4 rounded-md bg-ok-50 px-4 py-3 text-sm text-ok">
          Catálogo cargado: {result.product_count.toLocaleString("es-CO")} productos.
          {result.warnings.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-warn">
              {result.warnings.slice(0, 10).map((w, i) => <li key={i}>{w}</li>)}
              {result.warnings.length > 10 && <li>…y {result.warnings.length - 10} avisos más.</li>}
            </ul>
          )}
        </div>
      )}

      {info === null ? (
        <Loading />
      ) : !info.loaded ? (
        <Empty title="Aún no hay catálogo">Descarga la plantilla de productos desde Siigo (pasos de arriba) y cárgala aquí.</Empty>
      ) : (
        <>
          <section className="panel mb-6 flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4 text-sm">
            <StatusPill tone="ok">{info.product_count.toLocaleString("es-CO")} productos</StatusPill>
            <span>{info.active_count.toLocaleString("es-CO")} activos</span>
            <span className="text-ink-muted">Archivo: {info.filename}</span>
            <span className="text-ink-muted">Cargado: {dateTime(info.imported_at)}</span>
            <span className="text-ink-muted">{info.mappings} correspondencias aprendidas</span>
          </section>
          <div role="tablist" className="mb-4 flex gap-6 border-b border-line">
            {(["catalog", "mappings"] as const).map((t) => (
              <button
                key={t}
                role="tab"
                aria-selected={tab === t}
                onClick={() => setTab(t)}
                className={`-mb-px border-b-2 pb-2 text-sm font-semibold ${tab === t ? "border-pilot text-ink" : "border-transparent text-ink-muted hover:text-ink"}`}
              >
                {t === "catalog" ? "Catálogo" : "Correspondencias con proveedores"}
              </button>
            ))}
          </div>
          {tab === "catalog" ? <CatalogTable /> : <MappingsTable />}
        </>
      )}
    </>
  );
}

function CatalogTable() {
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Paged<CatalogProduct> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Paged<CatalogProduct>>(`/catalog/products?page=${page}&page_size=25${applied ? `&q=${encodeURIComponent(applied)}` : ""}`)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [page, applied]);

  return (
    <section className="panel overflow-hidden">
      <form
        className="flex gap-2 border-b border-line px-5 py-3"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setApplied(q.trim());
        }}
      >
        <label htmlFor="cat-q" className="sr-only">Buscar producto</label>
        <input id="cat-q" className="field h-9 max-w-sm" placeholder="Nombre, código o código de barras" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn-secondary h-9" type="submit">Buscar</button>
      </form>
      {error && <div className="p-5"><ErrorNote>{error}</ErrorNote></div>}
      {data && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
              <tr>
                <th className="px-5 py-2.5">Código</th>
                <th className="px-5 py-2.5">Nombre</th>
                <th className="px-5 py-2.5">Código de barras</th>
                <th className="px-5 py-2.5">Impuesto</th>
                <th className="px-5 py-2.5 text-right">Precio de venta 1</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.results.length === 0 && (
                <tr><td colSpan={5} className="px-5 py-6 text-ink-muted">Sin resultados.</td></tr>
              )}
              {data.results.map((p) => (
                <tr key={p.code} className={p.active ? "" : "text-ink-muted"}>
                  <td className="px-5 py-2.5 font-mono">{p.code}</td>
                  <td className="px-5 py-2.5">{p.name}{!p.active && <span className="ml-2 text-xs text-warn">Inactivo</span>}</td>
                  <td className="px-5 py-2.5 font-mono">{p.barcode ?? "—"}</td>
                  <td className="px-5 py-2.5">{p.charge_tax ?? "—"}</td>
                  <td className="num px-5 py-2.5 text-right">{money(p.sale_price_1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager page={page} total={data.total} pageSize={25} onPage={setPage} />}
    </section>
  );
}

function MappingsTable() {
  const [data, setData] = useState<Paged<Mapping> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api<Paged<Mapping>>("/catalog/mappings").then(setData).catch((e: ApiError) => setError(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);

  async function remove(id: string) {
    try {
      await api(`/catalog/mappings/${id}`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <Loading />;
  if (data.results.length === 0)
    return <Empty title="Aún no hay correspondencias">Se guardan al aprobar facturas: así StockPilot reconoce automáticamente los productos de cada proveedor.</Empty>;
  return (
    <section className="panel overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
          <tr>
            <th className="px-5 py-2.5">Proveedor (NIT)</th>
            <th className="px-5 py-2.5">Producto del proveedor</th>
            <th className="px-5 py-2.5">Código Siigo</th>
            <th className="px-5 py-2.5">Confirmada</th>
            <th className="px-5 py-2.5"><span className="sr-only">Acciones</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {data.results.map((m) => (
            <tr key={m.id}>
              <td className="px-5 py-2.5 font-mono">{m.supplier_nit}</td>
              <td className="px-5 py-2.5">{m.supplier_description}{m.supplier_code && <span className="ml-2 font-mono text-xs text-ink-muted">Ref {m.supplier_code}</span>}</td>
              <td className="px-5 py-2.5 font-mono">{m.siigo_code}</td>
              <td className="num px-5 py-2.5 text-ink-muted">{dateTime(m.confirmed_at)}</td>
              <td className="px-5 py-2.5 text-right">
                <button className="text-sm text-danger hover:underline" onClick={() => remove(m.id)}>Olvidar</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
