"use client";

import { FormEvent, useState } from "react";
import { ErrorNote } from "@/components/ui";
import { apiDownload, ApiError, post } from "@/services/api";
import { EXPORT_LABEL } from "@/services/format";
import type { ExportFile, InvoiceDetail } from "@/types/api";

/** Pasos para registrar en Siigo una factura aprobada, con sus archivos y el cierre. */
export function SiigoSteps({ inv, onRegistered }: { inv: InvoiceDetail; onRegistered: (d: InvoiceDetail) => void }) {
  const [ref, setRef] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [marking, setMarking] = useState<string | null>(null);
  const [exports, setExports] = useState<ExportFile[]>(inv.exports);
  const newFiles = exports.filter((e) => e.kind === "new_products");
  const guide = exports.find((e) => e.kind === "association_guide");
  const isXml = inv.source_kind === "xml" || inv.source_kind === "zip";

  async function download(e: ExportFile) {
    setError(null);
    try {
      await apiDownload(`/exports/${e.id}/download`, e.filename);
    } catch (err) {
      setError((err as ApiError).message);
    }
  }

  async function markImported(e: ExportFile) {
    setMarking(e.id);
    try {
      const updated = await post<ExportFile>(`/exports/${e.id}/mark-imported`);
      setExports((prev) => prev.map((x) => (x.id === e.id ? updated : x)));
    } catch (err) {
      setError((err as ApiError).message);
    } finally {
      setMarking(null);
    }
  }

  async function register(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onRegistered(await post<InvoiceDetail>(`/invoices/${inv.id}/register`, { siigo_document_ref: ref }));
    } catch (err) {
      setError((err as ApiError).message);
      setBusy(false);
    }
  }

  const steps: { title: string; body: React.ReactNode }[] = [];
  if (newFiles.length) {
    steps.push({
      title: "Crea los productos nuevos en Siigo",
      body: (
        <>
          <p>
            En Siigo: Productos → <strong>Crear / Importar</strong> → <strong>Importación de productos y servicios</strong> → Paso 2:
            selecciona el archivo y pulsa <strong>Importar</strong>.
          </p>
          <ul className="mt-2 space-y-2">
            {newFiles.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-2">
                <button className="btn-secondary h-8" onClick={() => download(f)}>Descargar {f.filename}</button>
                {f.imported_at ? (
                  <span className="text-sm text-ok">Importado en Siigo</span>
                ) : (
                  <button className="h-8 text-sm text-pilot hover:underline" disabled={marking === f.id} onClick={() => markImported(f)}>
                    Ya lo importé en Siigo
                  </button>
                )}
              </li>
            ))}
          </ul>
        </>
      ),
    });
  }
  steps.push({
    title: isXml ? "Importa el XML de la compra y asocia los ítems" : "Crea la compra manual en Siigo",
    body: (
      <>
        {isXml ? (
          <p>
            En Siigo: Inicio → <strong>Importa una Compra o Gasto desde XML o ZIP</strong> → selecciona el mismo XML o ZIP que
            cargaste aquí. En la tabla de ítems, busca para cada línea (N°) el producto de Siigo indicado en la guía, hasta que
            todas queden en estado <strong>Asociado</strong>. Revisa forma de pago y bodega, y guarda.
          </p>
        ) : (
          <p>
            Esta factura no tiene XML. En Siigo usa <strong>Crear compra manual</strong> y registra cada línea con el producto,
            cantidad y valor de la guía.
          </p>
        )}
        {guide && (
          <button className="btn-secondary mt-2 h-8" onClick={() => download(guide)}>
            Descargar {EXPORT_LABEL.association_guide.toLowerCase()} (Excel)
          </button>
        )}
        <div className="mt-3 overflow-x-auto rounded-md border border-line">
          <table className="w-full text-sm">
            <thead className="bg-surface text-left text-xs font-semibold text-ink-muted">
              <tr>
                <th className="px-3 py-2">N°</th>
                <th className="px-3 py-2">Descripción en la factura</th>
                <th className="px-3 py-2">Asociar con (código Siigo)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {inv.lines
                .filter((l) => l.match_status !== "excluded")
                .map((l) => (
                  <tr key={l.id}>
                    <td className="num px-3 py-2">{l.line_no}</td>
                    <td className="px-3 py-2">{l.name}</td>
                    <td className="px-3 py-2">
                      <span className="font-mono font-semibold">{l.siigo_code}</span> · {l.siigo_name}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {inv.lines.some((l) => l.match_status === "excluded") && (
          <p className="mt-2 text-sm text-warn">
            Hay líneas marcadas como «No registrar». Si importas el XML, Siigo las mostrará: elimínalas en Siigo antes de guardar.
          </p>
        )}
      </>
    ),
  });
  steps.push({
    title: "Confirma aquí el registro",
    body: (
      <form onSubmit={register} className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="siigo-ref" className="label">Número del comprobante en Siigo</label>
          <input id="siigo-ref" className="field w-56 font-mono" placeholder="Ej.: FC-1-73" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={60} required />
        </div>
        <button type="submit" className="btn-primary" disabled={busy || ref.trim().length < 2}>
          {busy ? "Guardando…" : "Marcar como registrada en Siigo"}
        </button>
        <p className="w-full text-xs text-ink-muted">Al marcarla se guardan los costos de esta compra y se proponen (sin aplicar) los cambios de precio.</p>
      </form>
    ),
  });

  return (
    <section className="panel mb-6" aria-labelledby="siigo-steps">
      <header className="border-b border-line px-5 py-3">
        <h2 id="siigo-steps" className="font-semibold">Registrar en Siigo</h2>
      </header>
      <ol className="divide-y divide-line">
        {steps.map((s, i) => (
          <li key={s.title} className="flex gap-4 px-5 py-4 text-sm">
            <span className="num flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy text-xs font-bold text-white">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <h3 className="mb-1 font-semibold">{s.title}</h3>
              {s.body}
            </div>
          </li>
        ))}
      </ol>
      {error && <div className="px-5 pb-4"><ErrorNote>{error}</ErrorNote></div>}
    </section>
  );
}
