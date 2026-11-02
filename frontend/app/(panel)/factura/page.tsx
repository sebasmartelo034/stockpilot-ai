"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { StatusPill } from "@/components/StatusPill";
import { ErrorNote, Loading, Modal } from "@/components/ui";
import { HeaderEditModal, LineEditModal } from "@/features/invoice/EditModals";
import { LinesTable, type LineAction } from "@/features/invoice/LinesTable";
import { NewProductModal } from "@/features/invoice/NewProductModal";
import { ProductPicker } from "@/features/invoice/ProductPicker";
import { QuestionsPanel, type QuestionAction } from "@/features/invoice/QuestionsPanel";
import { SiigoSteps } from "@/features/invoice/SiigoSteps";
import { useUser } from "@/hooks/sessionContext";
import { api, apiDownload, ApiError, patch, post } from "@/services/api";
import { dateOnly, dateTime, money, SOURCE_LABEL, STATUS_LABEL, STATUS_TONE } from "@/services/format";
import type { ApprovalSummary, InvoiceDetail, Line, Question } from "@/types/api";

type Dialog =
  | { kind: "pick"; line: Line }
  | { kind: "new"; line: Line; questionId?: string }
  | { kind: "editLine"; line: Line; focus?: string | null }
  | { kind: "editHeader"; focus?: string | null }
  | { kind: "exclude"; line: Line }
  | { kind: "approve"; summary: ApprovalSummary }
  | { kind: "reject" }
  | null;

const HEADER_FIELDS = new Set(["supplier_name", "supplier_nit", "invoice_number", "issue_date", "due_date", "payment_form", "subtotal", "vat_total", "discount_total", "withholdings_total", "total"]);

function InvoicePage() {
  const id = useSearchParams().get("id");
  const user = useUser();
  const [inv, setInv] = useState<InvoiceDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");

  const load = useCallback(() => {
    if (!id) return;
    api<InvoiceDetail>(`/invoices/${id}`).then(setInv).catch((e: ApiError) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);

  if (!id) return <ErrorNote>Falta el identificador de la factura.</ErrorNote>;
  if (error && !inv) return <ErrorNote>{error}</ErrorNote>;
  if (!inv) return <Loading />;

  const editable = inv.status === "needs_review" || inv.status === "ready";
  const isAdmin = user.role === "admin";
  const base = `/invoices/${inv.id}`;

  async function run<T>(fn: () => Promise<T>, after?: (r: T) => void) {
    setBusy(true);
    setError(null);
    try {
      const r = await fn();
      after?.(r);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  const setProduct = (line: Line, body: Record<string, unknown>) => post<InvoiceDetail>(`${base}/lines/${line.id}/product`, body).then((d) => {
    setInv(d);
    setDialog(null);
  });

  function onLineAction(line: Line, a: LineAction) {
    if (a === "pick") setDialog({ kind: "pick", line });
    else if (a === "create_new") setDialog({ kind: "new", line });
    else if (a === "edit") setDialog({ kind: "editLine", line });
    else if (a === "exclude") setDialog({ kind: "exclude", line });
    else run(() => setProduct(line, { action: a }));
  }

  async function onQuestion(q: Question, a: QuestionAction) {
    const line = q.line_no ? inv!.lines.find((l) => l.line_no === q.line_no) : undefined;
    if (a.type === "create_new" && line) return setDialog({ kind: "new", line, questionId: q.id });
    if (a.type === "pick" && line) return setDialog({ kind: "pick", line });
    if (a.type === "fill") {
      if (q.field === "catalog") return void (window.location.href = "/productos");
      if (line) return setDialog({ kind: "editLine", line, focus: q.field === "lot_expiry" ? "lot" : q.field });
      return setDialog({ kind: "editHeader", focus: q.field && HEADER_FIELDS.has(q.field) ? q.field : null });
    }
    if (a.type === "answer") {
      if (a.action === "exclude" && line) return setDialog({ kind: "exclude", line });
      await run(() => post<InvoiceDetail>(`${base}/questions/${q.id}/answer`, { action: a.action, payload: a.payload }), setInv);
    }
  }

  return (
    <>
      <nav className="mb-4 text-sm">
        <Link href={inv.status === "registered" || inv.status === "approved" || inv.status === "rejected" ? "/procesadas" : "/pendientes"} className="text-pilot hover:underline">
          ← Volver a la lista
        </Link>
      </nav>

      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight">{inv.supplier_name ?? "Factura sin procesar"}</h1>
            <StatusPill tone={STATUS_TONE[inv.status]}>{STATUS_LABEL[inv.status]}</StatusPill>
          </div>
          <p className="mt-1 text-sm text-ink-muted">
            {inv.supplier_nit && <span className="font-mono">NIT {inv.supplier_nit}{inv.supplier_dv ? `-${inv.supplier_dv}` : ""}</span>}
            {inv.invoice_number && <> · Factura <span className="font-mono">{inv.invoice_number}</span></>}
            {" · "}{SOURCE_LABEL[inv.source_kind]}
            {inv.siigo_document_ref && <> · Siigo <span className="font-mono">{inv.siigo_document_ref}</span></>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => run(() => apiDownload(`${base}/document`, "factura"))}>Ver documento original</button>
          {(inv.status === "uploaded" || inv.status === "failed" || inv.status === "extracting") && (
            <button className="btn-primary" disabled={busy} onClick={() => run(() => post<InvoiceDetail>(`${base}/process`), setInv)}>
              {busy ? "Leyendo la factura…" : inv.status === "uploaded" ? "Procesar factura" : inv.status === "extracting" ? "Reanudar lectura" : "Intentar de nuevo"}
            </button>
          )}
          {editable && <button className="btn-secondary" onClick={() => setDialog({ kind: "editHeader" })}>Corregir encabezado</button>}
          {!["registered", "rejected"].includes(inv.status) && (
            <button className="btn-secondary text-danger" onClick={() => setDialog({ kind: "reject" })}>Rechazar</button>
          )}
          {inv.status === "approved" && isAdmin && (
            <button className="btn-secondary" disabled={busy} onClick={() => run(() => post<InvoiceDetail>(`${base}/reopen`), setInv)}>Reabrir para corregir</button>
          )}
          {editable && isAdmin && (
            <button
              className="btn-primary"
              disabled={busy || inv.status !== "ready"}
              title={inv.status !== "ready" ? "Resuelve las dudas que impiden aprobar" : undefined}
              onClick={() => run(() => api<ApprovalSummary>(`${base}/approval-summary`), (summary) => setDialog({ kind: "approve", summary }))}
            >
              Aprobar factura
            </button>
          )}
        </div>
      </header>

      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {inv.status === "failed" && inv.error_message && <div className="mb-4"><ErrorNote>No se pudo leer la factura: {inv.error_message}</ErrorNote></div>}
      {inv.status === "rejected" && <p className="mb-4 rounded-md bg-surface px-4 py-3 text-sm">Rechazada: {inv.rejected_reason}</p>}
      {inv.status === "extracting" && !busy && (
        <p className="panel mb-6 px-5 py-4 text-sm text-ink-muted">La lectura de esta factura quedó en curso. Si lleva varios minutos así (por ejemplo, porque se cerró la página o se reinició StockPilot), pulsa «Reanudar lectura».</p>
      )}
      {inv.status === "uploaded" && (
        <p className="panel mb-6 px-5 py-4 text-sm text-ink-muted">La factura está cargada. Pulsa «Procesar factura» para leerla y compararla con tu catálogo.</p>
      )}
      {inv.status === "registered" && (
        <p className="mb-6 rounded-md bg-ok-50 px-4 py-3 text-sm text-ok">
          Registrada en Siigo como <span className="font-mono font-semibold">{inv.siigo_document_ref}</span> el {dateTime(inv.registered_at)}. Los costos quedaron guardados
          {" "}y los cambios de precio, si los hay, están en <Link href="/precios" className="font-semibold underline">Actualización de precios</Link>.
        </p>
      )}

      {inv.lines.length > 0 && (
        <dl className="mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line text-sm md:grid-cols-6">
          {[
            ["Emisión", dateOnly(inv.issue_date)],
            ["Vencimiento", dateOnly(inv.due_date)],
            ["Forma de pago", inv.payment_form ?? "—"],
            ["Subtotal", money(inv.subtotal)],
            ["IVA", money(inv.vat_total)],
            ["Total", money(inv.total)],
          ].map(([k, v]) => (
            <div key={k} className="bg-white px-4 py-3">
              <dt className="text-xs text-ink-muted">{k}</dt>
              <dd className="num mt-0.5 font-semibold">{v}</dd>
            </div>
          ))}
        </dl>
      )}

      {inv.warnings.length > 0 && (
        <ul className="mb-6 space-y-1 rounded-md bg-warn-50 px-4 py-3 text-sm text-warn">
          {inv.warnings.map((w, i) => <li key={i}>{w}</li>)}
        </ul>
      )}

      <QuestionsPanel questions={inv.questions} editable={editable} onAction={onQuestion} />

      {inv.status === "approved" && <SiigoSteps inv={inv} onRegistered={setInv} />}

      {inv.lines.length > 0 && <LinesTable lines={inv.lines} editable={editable} onAction={onLineAction} />}

      {inv.observations && (
        <section className="panel mt-6 px-5 py-4 text-sm">
          <h2 className="mb-1 font-semibold">Observaciones de la factura</h2>
          <p className="whitespace-pre-line text-ink-muted">{inv.observations}</p>
        </section>
      )}

      {dialog?.kind === "pick" && (
        <ProductPicker
          lineName={dialog.line.name}
          candidates={dialog.line.match_candidates}
          onPick={(code) => setProduct(dialog.line, { action: "select", code })}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "new" && (
        <NewProductModal line={dialog.line} onSave={(row) => setProduct(dialog.line, { action: "create_new", new_product: row })} onClose={() => setDialog(null)} />
      )}
      {dialog?.kind === "editLine" && (
        <LineEditModal
          line={dialog.line}
          focus={dialog.focus}
          onSave={(changes) => patch<InvoiceDetail>(`${base}/lines/${dialog.line.id}`, { changes }).then((d) => { setInv(d); setDialog(null); })}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "editHeader" && (
        <HeaderEditModal
          inv={inv}
          focus={dialog.focus}
          onSave={(changes) => patch<InvoiceDetail>(base, { changes }).then((d) => { setInv(d); setDialog(null); })}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "exclude" && (
        <Modal
          title="¿No registrar esta línea?"
          onClose={() => setDialog(null)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setDialog(null)}>Cancelar</button>
              <button className="btn-primary bg-danger hover:bg-danger/90" disabled={busy} onClick={() => run(() => setProduct(dialog.line, { action: "exclude" }))}>
                No registrar la línea
              </button>
            </>
          }
        >
          <p className="text-sm">
            La línea {dialog.line.line_no} («{dialog.line.name}») no se incluirá en la guía para Siigo ni en el historial de costos. Puedes volver a incluirla mientras la factura no esté aprobada.
          </p>
        </Modal>
      )}
      {dialog?.kind === "reject" && (
        <Modal
          title="Rechazar factura"
          onClose={() => setDialog(null)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setDialog(null)}>Cancelar</button>
              <button className="btn-primary bg-danger hover:bg-danger/90" disabled={busy} onClick={() => run(() => post<InvoiceDetail>(`${base}/reject`, { reason }), (d) => { setInv(d); setDialog(null); })}>
                Rechazar factura
              </button>
            </>
          }
        >
          <label htmlFor="reject-reason" className="label">Motivo</label>
          <textarea id="reject-reason" className="field h-24 py-2" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ej.: factura anulada por el proveedor" />
          <p className="mt-2 text-sm text-ink-muted">Una factura rechazada no genera archivos para Siigo. Si la vuelves a cargar, se procesará como nueva.</p>
        </Modal>
      )}
      {dialog?.kind === "approve" && (
        <Modal
          title="Aprobar factura"
          onClose={() => setDialog(null)}
          wide
          footer={
            <>
              <button className="btn-secondary" onClick={() => setDialog(null)}>Revisar de nuevo</button>
              <button className="btn-primary" disabled={busy} onClick={() => run(() => post<InvoiceDetail>(`${base}/approve`), (d) => { setInv(d); setDialog(null); })}>
                {busy ? "Generando archivos…" : "Aprobar y generar archivos para Siigo"}
              </button>
            </>
          }
        >
          <div className="space-y-3 text-sm">
            <p>Al aprobar, StockPilot hará lo siguiente. <strong>No modifica Siigo directamente</strong>: tú importas los archivos.</p>
            <ul className="list-disc space-y-1 pl-5">
              <li>Genera la guía de registro con {dialog.summary.lines_to_register} línea(s) para asociar en Siigo{dialog.summary.excluded ? ` (${dialog.summary.excluded} excluida(s))` : ""}.</li>
              {dialog.summary.new_products.length > 0 && (
                <li>
                  Genera el archivo de {dialog.summary.new_products.length} producto(s) nuevo(s) para importar en Siigo:{" "}
                  {dialog.summary.new_products.map((p) => `${p.code} ${p.name}`).join("; ")}.
                </li>
              )}
              <li>Guarda {dialog.summary.mappings_to_save} correspondencia(s) proveedor → producto para reconocerlos automáticamente en facturas futuras.</li>
            </ul>
            {dialog.summary.proposed_unreviewed.length > 0 && (
              <div className="rounded-md bg-warn-50 px-3 py-2 text-warn">
                <p className="font-semibold">Asociaciones propuestas que vas a confirmar al aprobar:</p>
                <ul className="mt-1 list-disc pl-5">
                  {dialog.summary.proposed_unreviewed.map((p) => (
                    <li key={p.line_no}>Línea {p.line_no}: «{p.name}» → {p.code} {p.siigo_name}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <InvoicePage />
    </Suspense>
  );
}
