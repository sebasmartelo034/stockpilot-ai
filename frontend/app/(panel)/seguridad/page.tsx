"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ErrorNote, Loading, Modal } from "@/components/ui";
import { api, ApiError, post } from "@/services/api";
import { dateTime } from "@/services/format";

type Security = {
  mfa_enabled: boolean;
  mfa_enabled_at: string | null;
  mfa_required: boolean;
  recovery_codes_left: number;
  password_changed_at: string | null;
  session_idle_minutes: number;
  sessions: { id: string; current: boolean; created_at: string; last_seen_at: string; ip_address: string | null; user_agent: string | null }[];
};

function device(ua: string | null): string {
  if (!ua) return "Desconocido";
  const os = /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iPhone/iPad" : /Windows/.test(ua) ? "Windows" : /Mac OS/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "Otro";
  const br = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "Navegador";
  return `${br} en ${os}`;
}

export default function SecurityPage() {
  const [data, setData] = useState<Security | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [setup, setSetup] = useState<{ secret: string } | null>(null);
  const [code, setCode] = useState("");
  const [pw, setPw] = useState({ current: "", next: "", repeat: "", code: "" });
  const [regen, setRegen] = useState(false);

  const load = useCallback(() => {
    api<Security>("/auth/security").then(setData).catch((e: ApiError) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setMsg(null);
    try {
      await fn();
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Loading />;

  const pwMismatch = pw.next !== "" && pw.repeat !== "" && pw.next !== pw.repeat;

  return (
    <>
      <PageHeader title="Seguridad de la cuenta" description="Verificación en dos pasos, contraseña y sesiones abiertas." />
      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {msg && <p role="status" className="mb-4 rounded-md bg-ok-50 px-3 py-2 text-sm text-ok">{msg}</p>}

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-semibold">Verificación en dos pasos</h2>
            {data.mfa_enabled ? <StatusPill tone="ok">Activa</StatusPill> : <StatusPill tone="warn">Inactiva</StatusPill>}
          </div>
          {data.mfa_enabled ? (
            <>
              <p className="mt-2 text-sm text-ink-muted">
                Activa desde {dateTime(data.mfa_enabled_at)}. Te quedan <strong>{data.recovery_codes_left}</strong> códigos de recuperación.
              </p>
              {data.recovery_codes_left <= 3 && <p className="mt-2 text-sm text-warn">Te quedan pocos códigos de recuperación: genera unos nuevos.</p>}
              <button className="btn-secondary mt-4" onClick={() => { setRegen(true); setCode(""); }}>Generar nuevos códigos de recuperación</button>
            </>
          ) : (
            <>
              <p className="mt-2 text-sm text-ink-muted">
                Además de la contraseña, pide un código que cambia cada 30 segundos en tu celular. Aunque alguien conozca tu contraseña, no puede entrar.
                {data.mfa_required ? " En internet es obligatoria." : " En internet será obligatoria; puedes activarla ya."}
              </p>
              <button className="btn-primary mt-4" disabled={busy} onClick={() => run(async () => { setSetup(await post<{ secret: string }>("/auth/mfa/setup")); setCode(""); })}>
                Activar
              </button>
            </>
          )}
        </section>

        <section className="panel p-5">
          <h2 className="font-semibold">Cambiar contraseña</h2>
          <p className="mt-1 text-sm text-ink-muted">
            Mínimo 12 caracteres. Mejor una frase larga que no uses en otro sitio. Al cambiarla se cierran tus sesiones en otros equipos.
            {data.password_changed_at && ` Último cambio: ${dateTime(data.password_changed_at)}.`}
          </p>
          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                const r = await post<{ sessions_closed: number }>("/auth/password", { current_password: pw.current, new_password: pw.next, code: pw.code || null });
                setPw({ current: "", next: "", repeat: "", code: "" });
                setMsg(`Contraseña cambiada.${r.sessions_closed ? ` Se cerraron ${r.sessions_closed} sesiones en otros equipos.` : ""}`);
              });
            }}
          >
            <div>
              <label className="label" htmlFor="pw-c">Contraseña actual</label>
              <input id="pw-c" type="password" autoComplete="current-password" className="field" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="pw-n">Nueva contraseña</label>
              <input id="pw-n" type="password" autoComplete="new-password" className="field" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="pw-r">Repite la nueva contraseña</label>
              <input id="pw-r" type="password" autoComplete="new-password" className="field" value={pw.repeat} onChange={(e) => setPw({ ...pw, repeat: e.target.value })} />
              {pwMismatch && <p className="mt-1 text-xs text-danger">No coinciden.</p>}
            </div>
            {data.mfa_enabled && (
              <div>
                <label className="label" htmlFor="pw-code">Código de tu app</label>
                <input id="pw-code" className="field w-40 font-mono" inputMode="numeric" maxLength={6} value={pw.code} onChange={(e) => setPw({ ...pw, code: e.target.value })} />
              </div>
            )}
            <button className="btn-primary" disabled={busy || !pw.current || pw.next.length < 12 || pw.next !== pw.repeat || (data.mfa_enabled && pw.code.length < 6)}>
              Cambiar contraseña
            </button>
          </form>
        </section>
      </div>

      <section className="panel mt-5 overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
          <div>
            <h2 className="font-semibold">Sesiones abiertas</h2>
            <p className="text-xs text-ink-muted">Una sesión se cierra sola tras {data.session_idle_minutes} minutos sin uso.</p>
          </div>
          <button
            className="btn-secondary h-8"
            disabled={busy || data.sessions.filter((s) => !s.current).length === 0}
            onClick={() => run(async () => { const r = await post<{ sessions_closed: number }>("/auth/sessions/revoke-others"); setMsg(`Se cerraron ${r.sessions_closed} sesiones.`); })}
          >
            Cerrar las demás sesiones
          </button>
        </header>
        <ul className="divide-y divide-line text-sm">
          {data.sessions.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
              <span>
                {device(s.user_agent)} {s.current && <StatusPill tone="info">Esta sesión</StatusPill>}
                <span className="block font-mono text-xs text-ink-muted">IP {s.ip_address ?? "—"}</span>
              </span>
              <span className="text-xs text-ink-muted">Inició {dateTime(s.created_at)} · Última actividad {dateTime(s.last_seen_at)}</span>
            </li>
          ))}
        </ul>
        <p className="border-t border-line px-5 py-3 text-xs text-ink-muted">Si ves una sesión que no reconoces: cierra las demás sesiones y cambia tu contraseña.</p>
      </section>

      {setup && (
        <Modal
          title="Activar verificación en dos pasos"
          onClose={() => setSetup(null)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setSetup(null)}>Cancelar</button>
              <button
                className="btn-primary"
                disabled={busy || code.trim().length < 6}
                onClick={() => run(async () => { const r = await post<{ recovery_codes: string[] }>("/auth/mfa/confirm", { code }); setSetup(null); setCodes(r.recovery_codes); })}
              >
                Activar
              </button>
            </>
          }
        >
          <ol className="list-decimal space-y-3 pl-5 text-sm">
            <li>Instala <strong>Google Authenticator</strong> o <strong>Microsoft Authenticator</strong> en tu celular.</li>
            <li>
              Elige <strong>Agregar → Ingresar una clave de configuración</strong>, nombre StockPilot, tipo basada en el tiempo, y esta clave:
              <span className="mt-2 block select-all break-all rounded-md border border-line bg-surface px-3 py-2 font-mono text-base">{setup.secret}</span>
            </li>
            <li>Escribe el código de 6 dígitos que muestra la app:</li>
          </ol>
          <input className="field mt-3 w-40 font-mono text-lg" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} aria-label="Código de la app" autoFocus />
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
        </Modal>
      )}

      {regen && (
        <Modal
          title="Nuevos códigos de recuperación"
          onClose={() => setRegen(false)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setRegen(false)}>Cancelar</button>
              <button
                className="btn-primary"
                disabled={busy || code.trim().length < 6}
                onClick={() => run(async () => { const r = await post<{ recovery_codes: string[] }>("/auth/mfa/recovery-codes", { code }); setRegen(false); setCodes(r.recovery_codes); })}
              >
                Generar
              </button>
            </>
          }
        >
          <p className="text-sm text-ink-muted">Los códigos anteriores dejarán de funcionar. Escribe el código actual de tu app:</p>
          <input className="field mt-3 w-40 font-mono text-lg" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} aria-label="Código de la app" autoFocus />
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
        </Modal>
      )}

      {codes && (
        <Modal title="Guarda tus códigos de recuperación" onClose={() => setCodes(null)} footer={<button className="btn-primary" onClick={() => setCodes(null)}>Ya los guardé</button>}>
          <p className="text-sm text-ink-muted">Cada código sirve una sola vez si no tienes el celular. Guárdalos fuera del computador. No se volverán a mostrar.</p>
          <ul className="mt-4 grid grid-cols-2 gap-2 rounded-md border border-line bg-surface p-4 font-mono text-sm">
            {codes.map((c) => <li key={c}>{c}</li>)}
          </ul>
        </Modal>
      )}
    </>
  );
}
