"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ErrorNote } from "@/components/ui";
import { api, apiUpload, ApiError, post } from "@/services/api";
import type { CatalogInfo, InvoiceDetail, InvoiceSummary } from "@/types/api";

const ACCEPT = ".xml,.zip,.pdf,.jpg,.jpeg,.png,application/pdf,application/xml,text/xml,application/zip,image/jpeg,image/png";
const MAX_MB = 15;

type Item = { file: File; status: "uploading" | "uploaded" | "error" | "duplicate"; invoice?: InvoiceSummary; error?: string; existingId?: string };

export default function NewInvoicePage() {
  const router = useRouter();
  const [items, setItems] = useState<Item[]>([]);
  const [drag, setDrag] = useState(false);
  const [processing, setProcessing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<CatalogInfo | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<CatalogInfo>("/catalog").then(setCatalog).catch(() => setCatalog(null));
  }, []);

  async function upload(files: FileList | File[]) {
    setError(null);
    for (const file of Array.from(files)) {
      if (file.size > MAX_MB * 1_000_000) {
        setItems((prev) => [...prev, { file, status: "error", error: `Pesa más de ${MAX_MB} MB.` }]);
        continue;
      }
      setItems((prev) => [...prev, { file, status: "uploading" }]);
      try {
        const inv = await apiUpload<InvoiceSummary>("/invoices", file);
        setItems((prev) => prev.map((it) => (it.file === file ? { ...it, status: "uploaded", invoice: inv } : it)));
      } catch (e) {
        const err = e as ApiError;
        const existingId = (err.detail as { invoice_id?: string } | undefined)?.invoice_id;
        setItems((prev) =>
          prev.map((it) => (it.file === file ? { ...it, status: existingId ? "duplicate" : "error", error: err.message, existingId } : it)),
        );
      }
    }
  }

  async function processInvoice(id: string) {
    setProcessing(id);
    setError(null);
    try {
      await post<InvoiceDetail>(`/invoices/${id}/process`);
      router.push(`/factura?id=${id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setProcessing(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Nueva factura"
        description="Carga la factura del proveedor. StockPilot no la procesa hasta que pulses «Procesar factura»."
      />

      {catalog && !catalog.loaded && (
        <p className="mb-4 rounded-md bg-warn-50 px-4 py-3 text-sm text-warn">
          Aún no has cargado el catálogo de Siigo. Puedes cargar facturas, pero para identificar los productos primero
          carga el catálogo en <Link href="/productos" className="font-semibold underline">Productos</Link>.
        </p>
      )}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          upload(e.dataTransfer.files);
        }}
        className={`panel flex flex-col items-center justify-center border-2 border-dashed px-6 py-12 text-center transition-colors ${drag ? "border-pilot bg-pilot-50" : "border-line"}`}
      >
        <p className="text-lg font-semibold">Arrastra aquí la factura</p>
        <p className="mt-1 max-w-lg text-sm text-ink-muted">
          Mejor opción: el <strong>XML o ZIP</strong> de la factura electrónica que te envía el proveedor (se lee sin errores de
          interpretación). También: PDF o foto (JPG, PNG) tomada de frente, con buena luz y toda la hoja visible.
        </p>
        <button className="btn-primary mt-5" onClick={() => input.current?.click()}>
          Seleccionar archivos
        </button>
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          multiple
          className="sr-only"
          onChange={(e) => {
            if (e.target.files) upload(e.target.files);
            e.target.value = "";
          }}
        />
        <p className="mt-3 text-xs text-ink-muted">Máximo {MAX_MB} MB por archivo.</p>
      </div>

      {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}

      {items.length > 0 && (
        <ul className="panel mt-6 divide-y divide-line">
          {items.map((it, idx) => (
            <li key={idx} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
              <div className="min-w-0">
                <p className="truncate font-medium">{it.file.name}</p>
                <p className="text-sm text-ink-muted">
                  {it.status === "uploading" && "Cargando…"}
                  {it.status === "uploaded" && "Cargada. Lista para procesar."}
                  {it.status === "duplicate" && "Este archivo ya se había cargado."}
                  {it.status === "error" && <span className="text-danger">{it.error}</span>}
                </p>
              </div>
              {it.status === "uploaded" && it.invoice && (
                <button className="btn-primary" disabled={processing !== null} onClick={() => processInvoice(it.invoice!.id)}>
                  {processing === it.invoice.id ? "Leyendo la factura…" : "Procesar factura"}
                </button>
              )}
              {it.status === "duplicate" && it.existingId && (
                <Link href={`/factura?id=${it.existingId}`} className="btn-secondary">
                  Ver la factura existente
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
      {processing && (
        <p className="mt-3 text-sm text-ink-muted" aria-live="polite">
          Leyendo y validando la factura. Un PDF o una foto puede tardar hasta un minuto.
        </p>
      )}
    </>
  );
}
