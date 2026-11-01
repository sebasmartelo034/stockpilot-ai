"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { useUser } from "@/hooks/sessionContext";
import { api, ApiError } from "@/services/api";
import { dateTime, money } from "@/services/format";
import type { Paged, SiigoProductRow, SiigoPurchaseRow, SiigoStatus, SiigoSupplierRow } from "@/types/api";

type Tab = "products" | "suppliers" | "purchases";
const TABS: { id: Tab; label: string }[] = [
  { id: "products", label: "Productos" },
  { id: "suppliers", label: "Proveedores" },
  { id: "purchases", label: "Facturas de compra" },
];

export default function SiigoPage() {
  const user = useUser();
  const [status, setStatus] = useState<SiigoStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    api<SiigoStatus>("/siigo/connection").then(setStatus).catch((e: ApiError) => setError(e.message));
  }, []);

  async function runTest() {
    setTesting(true);
    setError(null);
    try {
      setStatus(await api<SiigoStatus>("/siigo/connection/test", { method: "POST" }));
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setTesting(false);
    }
  }

  if (!status) return error ? <p role="alert" className="panel p-5 text-sm text-danger">{error}</p> : <p className="text-sm text-ink-muted">Cargando…</p>;

  const isAdmin = user.role === "admin";
  const showForm = isAdmin && (!status.configured || editing);

  return (
    <>
      <PageHeader
        title="Conexión con Siigo"
        description="StockPilot usa la API oficial de Siigo Nube. Las credenciales se guardan cifradas en el servidor y nunca llegan al navegador."
      />

      <section className="panel mb-6 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <h2 className="text-lg font-semibold">Estado</h2>
              {!status.configured ? (
                <StatusPill tone="neutral">Sin configurar</StatusPill>
              ) : status.last_test_ok ? (
                <StatusPill tone="ok">Conectado</StatusPill>
              ) : status.last_test_ok === false ? (
                <StatusPill tone="danger">Error de conexión</StatusPill>
              ) : (
                <StatusPill tone="warn">Sin probar</StatusPill>
              )}
            </div>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
              {status.configured && (
                <>
                  <dt className="text-ink-muted">Usuario API</dt>
                  <dd className="font-mono">{status.username_masked}</dd>
                </>
              )}
              <dt className="text-ink-muted">Partner-Id</dt>
              <dd className="font-mono">{status.partner_id}</dd>
              <dt className="text-ink-muted">Última prueba</dt>
              <dd>{dateTime(status.last_test_at)}</dd>
            </dl>
            {status.last_error && <p className="mt-3 rounded-md bg-danger-50 px-3 py-2 text-sm text-danger">{status.last_error}</p>}
          </div>
          {status.configured && (
            <div className="flex gap-2">
              {isAdmin && !editing && (
                <button className="btn-secondary" onClick={() => setEditing(true)}>Cambiar credenciales</button>
              )}
              <button className="btn-primary" onClick={runTest} disabled={testing}>
                {testing ? "Probando…" : "Probar conexión"}
              </button>
            </div>
          )}
        </div>
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
        {!status.configured && !isAdmin && (
          <p className="mt-3 text-sm text-ink-muted">Un administrador debe configurar las credenciales de Siigo.</p>
        )}
      </section>

      {showForm && (
        <CredentialsForm
          onSaved={(s) => {
            setStatus(s);
            setEditing(false);
          }}
          onCancel={status.configured ? () => setEditing(false) : undefined}
        />
      )}

      {status.last_test_ok && <SiigoBrowser />}
    </>
  );
}

function CredentialsForm({ onSaved, onCancel }: { onSaved: (s: SiigoStatus) => void; onCancel?: () => void }) {
  const [username, setUsername] = useState("");
  const [accessKey, setAccessKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSaved(await api<SiigoStatus>("/siigo/connection", { method: "PUT", body: JSON.stringify({ username, access_key: accessKey }) }));
      setAccessKey("");
    } catch (err) {
      setError((err as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel mb-6 p-5">
      <h2 className="text-lg font-semibold">Credenciales de Siigo API</h2>
      <p className="mt-1 max-w-2xl text-sm text-ink-muted">
        En Siigo Nube: Alianzas → Mi credencial API. Copia el usuario API y el access key. Después de guardar, usa
        «Probar conexión»: la prueba solo hace consultas de lectura.
      </p>
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="siigo-user" className="label">Usuario API</label>
          <input id="siigo-user" className="field" autoComplete="off" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </div>
        <div>
          <label htmlFor="siigo-key" className="label">Access key</label>
          <input id="siigo-key" type="password" className="field font-mono" autoComplete="new-password" value={accessKey} onChange={(e) => setAccessKey(e.target.value)} required />
        </div>
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      <div className="mt-5 flex gap-2">
        <button type="submit" className="btn-primary" disabled={busy || username.length < 3 || accessKey.length < 8}>
          {busy ? "Guardando…" : "Guardar credenciales"}
        </button>
        {onCancel && <button type="button" className="btn-secondary" onClick={onCancel}>Cancelar</button>}
      </div>
    </form>
  );
}

function SiigoBrowser() {
  const [tab, setTab] = useState<Tab>("products");
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");
  const [data, setData] = useState<Paged<unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (applied && tab === "products") params.set("code", applied);
    if (applied && tab === "suppliers") params.set("identification", applied.replace(/[^0-9]/g, ""));
    try {
      setData(await api<Paged<unknown>>(`/siigo/${tab}?${params}`));
    } catch (e) {
      setError((e as ApiError).message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [tab, page, applied]);

  useEffect(() => {
    load();
  }, [load]);

  const totalPages = data?.total ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const searchLabel = tab === "products" ? "Código exacto del producto" : "NIT del proveedor (sin dígito de verificación)";

  return (
    <section className="panel">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 pt-4">
        <div role="tablist" className="flex gap-6">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => {
                setTab(t.id);
                setPage(1);
                setQuery("");
                setApplied("");
              }}
              className={`-mb-px border-b-2 pb-3 text-sm font-semibold ${tab === t.id ? "border-pilot text-ink" : "border-transparent text-ink-muted hover:text-ink"}`}
            >
              {t.label}
            </button>
          ))}
        </div>
        {tab !== "purchases" && (
          <form
            className="mb-3 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              setPage(1);
              setApplied(query.trim());
            }}
          >
            <label htmlFor="siigo-search" className="sr-only">{searchLabel}</label>
            <input id="siigo-search" className="field h-9 w-56 font-mono text-sm" placeholder={searchLabel} value={query} onChange={(e) => setQuery(e.target.value)} />
            <button type="submit" className="btn-secondary h-9">Buscar</button>
          </form>
        )}
      </div>

      <div className="overflow-x-auto">
        {error ? (
          <p role="alert" className="px-5 py-6 text-sm text-danger">{error}</p>
        ) : loading && !data ? (
          <p className="px-5 py-6 text-sm text-ink-muted">Consultando Siigo…</p>
        ) : data && data.results.length === 0 ? (
          <p className="px-5 py-6 text-sm text-ink-muted">Siigo no devolvió resultados{applied ? ` para «${applied}»` : ""}.</p>
        ) : data ? (
          <ResultsTable tab={tab} rows={data.results} />
        ) : null}
      </div>

      {data && data.results.length > 0 && (
        <footer className="flex items-center justify-between border-t border-line px-5 py-3 text-sm text-ink-muted">
          <span className="num">{data.total !== null ? `${data.total.toLocaleString("es-CO")} registros en Siigo` : ""}</span>
          <div className="flex items-center gap-2">
            <button className="btn-secondary h-8" disabled={page <= 1 || loading} onClick={() => setPage((p) => p - 1)}>Anterior</button>
            <span className="num">Página {page} de {totalPages}</span>
            <button className="btn-secondary h-8" disabled={page >= totalPages || loading} onClick={() => setPage((p) => p + 1)}>Siguiente</button>
          </div>
        </footer>
      )}
    </section>
  );
}

const th = "px-5 py-2.5 text-left text-xs font-semibold text-ink-muted";
const td = "px-5 py-2.5 align-top";

function ResultsTable({ tab, rows }: { tab: Tab; rows: unknown[] }) {
  if (tab === "products") {
    return (
      <table className="w-full text-sm">
        <thead className="bg-surface"><tr><th className={th}>Código</th><th className={th}>Nombre</th><th className={th}>Marca</th><th className={th}>Código de barras</th><th className={`${th} text-right`}>Disponible</th><th className={`${th} text-right`}>Precio de venta</th></tr></thead>
        <tbody className="divide-y divide-line">
          {(rows as SiigoProductRow[]).map((p) => (
            <tr key={p.id}>
              <td className={`${td} font-mono`}>{p.code}</td>
              <td className={td}>{p.name}{p.active === false && <span className="ml-2 text-xs text-warn">Inactivo</span>}</td>
              <td className={td}>{p.brand ?? "—"}</td>
              <td className={`${td} font-mono`}>{p.barcode ?? "—"}</td>
              <td className={`${td} num text-right`}>{p.available_quantity ?? "—"}</td>
              <td className={`${td} num text-right`}>{money(p.sale_price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  if (tab === "suppliers") {
    return (
      <table className="w-full text-sm">
        <thead className="bg-surface"><tr><th className={th}>NIT</th><th className={th}>Nombre</th><th className={th}>Estado</th></tr></thead>
        <tbody className="divide-y divide-line">
          {(rows as SiigoSupplierRow[]).map((s) => (
            <tr key={s.id}>
              <td className={`${td} font-mono`}>{s.identification}{s.check_digit ? `-${s.check_digit}` : ""}</td>
              <td className={td}>{s.name}</td>
              <td className={td}>{s.active === false ? "Inactivo" : "Activo"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  return (
    <table className="w-full text-sm">
      <thead className="bg-surface"><tr><th className={th}>Comprobante</th><th className={th}>Fecha</th><th className={th}>Proveedor</th><th className={th}>Factura del proveedor</th><th className={`${th} text-right`}>Total</th></tr></thead>
      <tbody className="divide-y divide-line">
        {(rows as SiigoPurchaseRow[]).map((p) => (
          <tr key={p.id}>
            <td className={`${td} font-mono`}>{p.name ?? "—"}</td>
            <td className={`${td} num`}>{p.date ?? "—"}</td>
            <td className={`${td} font-mono`}>{p.supplier ?? "—"}</td>
            <td className={`${td} font-mono`}>{p.provider_invoice ? `${p.provider_invoice.prefix ?? ""}${p.provider_invoice.number ?? ""}` : "—"}</td>
            <td className={`${td} num text-right`}>{money(p.total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
