"use client";

import { useState } from "react";
import type { Question } from "@/types/api";

const KIND_LABEL: Record<string, string> = {
  unknown_product: "Producto desconocido",
  confirm_match: "Confirmar producto",
  math_mismatch: "Diferencia en valores",
  missing_data: "Dato faltante",
  price_change: "Cambio de costo",
  regulatory: "Datos del medicamento",
};

export type QuestionAction =
  | { type: "answer"; action: string; payload?: Record<string, unknown> }
  | { type: "create_new" }
  | { type: "fill" }
  | { type: "pick" };

export function QuestionsPanel({ questions, editable, onAction }: { questions: Question[]; editable: boolean; onAction: (q: Question, a: QuestionAction) => Promise<void> }) {
  const open = questions.filter((q) => q.status === "open" || q.status === "postponed");
  const [busy, setBusy] = useState<string | null>(null);
  if (open.length === 0) return null;
  const blocking = open.filter((q) => q.blocking).length;

  async function run(q: Question, a: QuestionAction) {
    setBusy(q.id);
    try {
      await onAction(q, a);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel mb-6 border-warn/40" aria-labelledby="questions-title">
      <header className="border-b border-line px-5 py-3">
        <h2 id="questions-title" className="font-semibold">
          Dudas por resolver
          <span className="ml-2 text-sm font-normal text-ink-muted">
            {blocking > 0 ? `${blocking} impiden aprobar` : "Ninguna impide aprobar"}
          </span>
        </h2>
      </header>
      <ul className="divide-y divide-line">
        {open.map((q) => (
          <li key={q.id} className="px-5 py-4">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
              <span className={`font-semibold ${q.blocking ? "text-warn" : "text-ink-muted"}`}>{KIND_LABEL[q.kind] ?? q.kind}</span>
              {q.line_no && <span className="text-ink-muted">Línea {q.line_no}</span>}
              {q.status === "postponed" && <span className="text-ink-muted">Pospuesta</span>}
            </div>
            <p className="max-w-3xl text-sm">{q.question}</p>
            {editable && (
              <div className="mt-3 flex flex-wrap gap-2">
                {q.options.map((o, i) => {
                  let a: QuestionAction;
                  if (o.action === "select") a = { type: "answer", action: "select", payload: { code: o.code } };
                  else if (o.action === "create_new") a = { type: "create_new" };
                  else if (o.action === "fill") a = { type: "fill" };
                  else a = { type: "answer", action: o.action };
                  return (
                    <button
                      key={i}
                      className={`btn-secondary h-auto min-h-8 py-1.5 text-left ${o.action === "select" ? "max-w-md" : ""}`}
                      disabled={busy !== null}
                      onClick={() => run(q, a)}
                      title={o.note || undefined}
                    >
                      <span>
                        {o.action === "select" ? `Es: ${o.label}` : o.label}
                        {o.note && <span className="block text-xs font-normal text-warn">{o.note}</span>}
                      </span>
                    </button>
                  );
                })}
                {(q.kind === "unknown_product" || q.kind === "confirm_match") && (
                  <button className="btn-secondary h-8" disabled={busy !== null} onClick={() => run(q, { type: "pick" })}>
                    Buscar otro producto
                  </button>
                )}
                {q.status === "open" && (
                  <button className="h-8 px-2 text-sm text-ink-muted underline-offset-4 hover:underline" disabled={busy !== null} onClick={() => run(q, { type: "answer", action: "postpone" })}>
                    Posponer
                  </button>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
