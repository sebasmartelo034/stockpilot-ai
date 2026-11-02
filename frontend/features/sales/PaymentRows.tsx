"use client";

export function PaymentRows({
  pays,
  methods,
  onChange,
  onRemove,
}: {
  pays: { key: string; method: string; amount: string; reference: string }[];
  methods: string[];
  onChange: (key: string, patch: Partial<{ method: string; amount: string; reference: string }>) => void;
  onRemove: (key: string) => void;
}) {
  return (
    <div className="space-y-2">
      {pays.map((p, i) => (
        <div key={p.key} className="flex flex-wrap items-end gap-2">
          <div>
            <label className="label" htmlFor={`pm-${p.key}`}>Medio {i + 1}</label>
            <select id={`pm-${p.key}`} className="field w-48" value={p.method} onChange={(e) => onChange(p.key, { method: e.target.value })}>
              {!methods.includes(p.method) && <option value={p.method}>{p.method || "Elegir…"}</option>}
              {methods.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor={`pa-${p.key}`}>Monto</label>
            <input id={`pa-${p.key}`} className="field w-36" inputMode="decimal" value={p.amount} onChange={(e) => onChange(p.key, { amount: e.target.value })} placeholder={pays.length === 1 ? "El total" : ""} />
          </div>
          <div>
            <label className="label" htmlFor={`pr-${p.key}`}>Referencia (opcional)</label>
            <input id={`pr-${p.key}`} className="field w-40" value={p.reference} onChange={(e) => onChange(p.key, { reference: e.target.value })} maxLength={60} />
          </div>
          {pays.length > 1 && <button className="mb-2 text-sm text-danger hover:underline" onClick={() => onRemove(p.key)}>Quitar</button>}
        </div>
      ))}
    </div>
  );
}
