"use client";

import { useEffect, useRef, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { Empty, ErrorNote, Loading, Modal } from "@/components/ui";
import { CustomerFields, emptyCustomer, type CustomerFormValue } from "@/features/sales/CustomerForm";
import { useUser } from "@/hooks/sessionContext";
import { api, ApiError, apiUpload, patch, post } from "@/services/api";
import type { Customer } from "@/types/sales";

type ImportResult = { created: number; updated: number; skipped: number; columns: Record<string, string>; warnings: string[] };

export default function CustomersPage() {
  const user = useUser();
  const [q, setQ] = useState("");
  const [data, setData] = useState<{ total: number; results: Customer[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Customer | "new" | null>(null);
  const [form, setForm] = useState<CustomerFormValue>(emptyCustomer());
  const [busy, setBusy] = useState(false);
  const [imported, setImported] = useState<ImportResult | null>(null);
  const [reload, setReload] = useState(0);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      api<{ total: number; results: Customer[] }>(`/customers?q=${encodeURIComponent(q.trim())}&limit=50`)
        .then(setData)
        .catch((e: ApiError) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q, reload]);

  function open(c: Customer | "new") {
    setForm(c === "new" ? emptyCustomer() : { id_type: c.id_type, id_number: c.id_number, name: c.name, phone: c.phone ?? "", email: c.email ?? "", address: c.address ?? "", city: c.city ?? "" });
    setError(null);
    setEditing(c);
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      if (editing === "new") await post<Customer>("/customers", form);
      else if (editing) await patch<Customer>(`/customers/${editing.id}`, { name: form.name, phone: form.phone, email: form.email, address: form.address, city: form.city });
      setEditing(null);
      setReload((n) => n + 1);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  async function importFile(file: File) {
    setBusy(true);
    setError(null);
    try {
      setImported(await apiUpload<ImportResult>("/customers/import", file));
      setReload((n) => n + 1);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <>
      <PageHeader
        title="Clientes"
        description="Clientes para tus ventas. No se repiten: el número de documento es único. Puedes cargarlos desde un Excel exportado de Siigo."
        actions={
          <div className="flex flex-wrap gap-2">
            {user.role === "admin" && (
              <>
                <input ref={fileRef} type="file" accept=".xlsx" className="hidden" onChange={(e) => e.target.files?.[0] && importFile(e.target.files[0])} />
                <button className="btn-secondary" disabled={busy} onClick={() => fileRef.current?.click()}>{busy ? "Cargando…" : "Cargar Excel de Siigo"}</button>
              </>
            )}
            <button className="btn-primary" onClick={() => open("new")}>Nuevo cliente</button>
          </div>
        }
      />

      {error && !editing && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}

      {imported && (
        <section className="panel mb-5 p-5 text-sm">
          <p className="font-semibold">
            Importación: {imported.created} nuevos, {imported.updated} completados, {imported.skipped} omitidos.
          </p>
          <p className="mt-1 text-ink-muted">Columnas reconocidas: {Object.values(imported.columns).join(", ")}.</p>
          {imported.warnings.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-warn">
              {imported.warnings.slice(0, 10).map((w) => <li key={w}>{w}</li>)}
            </ul>
          )}
        </section>
      )}

      <div className="mb-4 max-w-md">
        <label htmlFor="c-q" className="label">Buscar por nombre o documento</label>
        <input id="c-q" className="field" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty title="Sin clientes">Crea uno o carga el Excel de clientes de Siigo.</Empty>
      ) : (
        <section className="panel overflow-hidden">
          <p className="border-b border-line px-5 py-2 text-xs text-ink-muted">{data.total} clientes en total{q.trim() ? ` · mostrando coincidencias` : " · mostrando los primeros 50"}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
                <tr>
                  <th className="px-5 py-2">Cliente</th>
                  <th className="px-3 py-2">Documento</th>
                  <th className="px-3 py-2">Contacto</th>
                  <th className="px-3 py-2">Origen</th>
                  <th className="px-3 py-2"><span className="sr-only">Editar</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.results.map((c) => (
                  <tr key={c.id}>
                    <td className="px-5 py-2.5 font-medium">{c.name}</td>
                    <td className="px-3 py-2.5 font-mono">{c.id_type} {c.id_number}{c.check_digit ? `-${c.check_digit}` : ""}</td>
                    <td className="px-3 py-2.5 text-ink-muted">{[c.phone, c.email, c.city].filter(Boolean).join(" · ") || "—"}</td>
                    <td className="px-3 py-2.5">{c.source === "siigo" ? "Siigo" : <span className="text-warn">StockPilot</span>}</td>
                    <td className="px-3 py-2.5 text-right">
                      {!c.is_final_consumer && <button className="text-pilot hover:underline" onClick={() => open(c)}>Editar</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="mt-6 text-sm text-ink-muted">
        <h2 className="font-semibold text-ink">Cómo traer tus clientes de Siigo</h2>
        <p className="mt-1">
          En Siigo Nube, busca la lista de clientes (terceros) y expórtala a Excel; luego usa “Cargar Excel de Siigo”. StockPilot reconoce las
          columnas por su nombre (identificación, nombre, teléfono, correo, ciudad), no crea duplicados y te dice qué filas omitió.
          “StockPilot” en Origen significa que ese cliente se creó aquí y quizá no exista todavía en Siigo.
        </p>
      </section>

      {editing && (
        <Modal
          title={editing === "new" ? "Nuevo cliente" : "Editar cliente"}
          onClose={() => setEditing(null)}
          wide
          footer={
            <>
              <button className="btn-secondary" onClick={() => setEditing(null)}>Cancelar</button>
              <button className="btn-primary" disabled={busy || !form.id_number.trim() || form.name.trim().length < 3} onClick={save}>{busy ? "Guardando…" : "Guardar"}</button>
            </>
          }
        >
          <CustomerFields value={form} onChange={setForm} lockId={editing !== "new"} idPrefix="ce" />
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
        </Modal>
      )}
    </>
  );
}
