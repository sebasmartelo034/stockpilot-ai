"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { LogoMark } from "@/components/Logo";
import { api, ApiError } from "@/services/api";

type LoginResult =
  | { status: "ok"; recovery_codes?: string[] }
  | { status: "mfa_required" }
  | { status: "mfa_setup"; secret: string; otpauth: string };

type Step = "password" | "code" | "setup" | "codes";

export default function LoginPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("password");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [secret, setSecret] = useState("");
  const [recovery, setRecovery] = useState<string[]>([]);
  const [saved, setSaved] = useState(false);
  const [useRecovery, setUseRecovery] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api<LoginResult>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, code: step === "password" ? null : code.trim() || null }),
      });
      if (r.status === "mfa_required") {
        setStep("code");
        setCode("");
      } else if (r.status === "mfa_setup") {
        setSecret(r.secret);
        setStep("setup");
        setCode("");
      } else if (r.recovery_codes?.length) {
        setRecovery(r.recovery_codes);
        setStep("codes");
      } else {
        setPassword("");
        router.replace("/");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No fue posible iniciar sesión.");
      if (err instanceof ApiError && err.status === 429) setStep("password");
    } finally {
      setBusy(false);
    }
  }

  function restart() {
    setStep("password");
    setCode("");
    setError(null);
  }

  return (
    <main className="grid min-h-screen md:grid-cols-[1fr_minmax(380px,480px)]">
      <section className="relative hidden overflow-hidden bg-navy md:block">
        <div className="absolute -right-40 top-1/2 -translate-y-1/2 opacity-[0.12]">
          <LogoMark size={720} />
        </div>
        <div className="relative flex h-full flex-col justify-end p-14 text-white">
          <h1 className="max-w-md text-3xl font-bold tracking-tight">Compras y ventas revisadas antes de llegar a Siigo.</h1>
          <p className="mt-4 max-w-md text-base text-navy-300">StockPilot lee, reconoce tus productos y te pregunta cuando algo no cuadra. Tú apruebas.</p>
        </div>
      </section>

      <section className="flex items-center justify-center bg-white px-6 py-12">
        {step === "codes" ? (
          <div className="w-full max-w-sm">
            <h2 className="text-2xl font-bold tracking-tight">Guarda tus códigos de recuperación</h2>
            <p className="mt-2 text-sm text-ink-muted">
              Si pierdes el celular, cada uno de estos códigos te deja entrar una sola vez en lugar del código de la app.
              Guárdalos fuera del computador (en papel o en tu gestor de contraseñas). No se volverán a mostrar.
            </p>
            <ul className="mt-5 grid grid-cols-2 gap-2 rounded-md border border-line bg-surface p-4 font-mono text-sm">
              {recovery.map((c) => <li key={c}>{c}</li>)}
            </ul>
            <label className="mt-5 flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
              Ya los guardé en un lugar seguro.
            </label>
            <button className="btn-primary mt-6 w-full" disabled={!saved} onClick={() => { setRecovery([]); router.replace("/"); }}>
              Entrar a StockPilot
            </button>
          </div>
        ) : (
          <form onSubmit={submit} className="w-full max-w-sm" noValidate>
            <div className="mb-10 flex items-center gap-2.5 md:hidden">
              <LogoMark tone="dark" />
              <span className="text-lg font-bold">StockPilot AI</span>
            </div>

            {step === "password" && (
              <>
                <h2 className="text-2xl font-bold tracking-tight">Inicia sesión</h2>
                <p className="mt-1 text-sm text-ink-muted">Usa la cuenta que te asignó el administrador.</p>
                <div className="mt-8 space-y-4">
                  <div>
                    <label htmlFor="email" className="label">Correo</label>
                    <input id="email" type="email" autoComplete="username" required className="field" value={email} onChange={(e) => setEmail(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="password" className="label">Contraseña</label>
                    <input id="password" type="password" autoComplete="current-password" required className="field" value={password} onChange={(e) => setPassword(e.target.value)} />
                  </div>
                </div>
              </>
            )}

            {step === "code" && (
              <>
                <h2 className="text-2xl font-bold tracking-tight">Verificación en dos pasos</h2>
                <p className="mt-1 text-sm text-ink-muted">
                  {useRecovery ? "Escribe uno de tus códigos de recuperación (formato ABCDE-FGHIJ)." : "Escribe el código de 6 dígitos que muestra tu app de autenticación."}
                </p>
                <div className="mt-8">
                  <label htmlFor="code" className="label">{useRecovery ? "Código de recuperación" : "Código"}</label>
                  <input
                    id="code"
                    className="field font-mono text-lg tracking-widest"
                    inputMode={useRecovery ? "text" : "numeric"}
                    autoComplete="one-time-code"
                    maxLength={useRecovery ? 11 : 6}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    autoFocus
                  />
                </div>
                <button type="button" className="mt-3 text-sm text-pilot hover:underline" onClick={() => { setUseRecovery(!useRecovery); setCode(""); }}>
                  {useRecovery ? "Usar el código de la app" : "No tengo el celular: usar un código de recuperación"}
                </button>
              </>
            )}

            {step === "setup" && (
              <>
                <h2 className="text-2xl font-bold tracking-tight">Activa la verificación en dos pasos</h2>
                <p className="mt-1 text-sm text-ink-muted">Es obligatoria para entrar desde internet. Se hace una sola vez.</p>
                <ol className="mt-6 list-decimal space-y-3 pl-5 text-sm">
                  <li>Instala en tu celular <strong>Google Authenticator</strong> o <strong>Microsoft Authenticator</strong>.</li>
                  <li>
                    En la app elige <strong>Agregar → Ingresar una clave de configuración</strong>. Nombre: StockPilot. Clave:
                    <span className="mt-2 block select-all break-all rounded-md border border-line bg-surface px-3 py-2 font-mono text-base tracking-wide">{secret}</span>
                    Tipo: <strong>basada en el tiempo</strong>.
                  </li>
                  <li>Escribe aquí el código de 6 dígitos que aparece en la app.</li>
                </ol>
                <div className="mt-5">
                  <label htmlFor="code" className="label">Código de la app</label>
                  <input id="code" className="field font-mono text-lg tracking-widest" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} autoFocus />
                </div>
              </>
            )}

            {error && <p role="alert" className="mt-4 rounded-md bg-danger-50 px-3 py-2 text-sm text-danger">{error}</p>}

            <button
              type="submit"
              disabled={busy || !email || !password || (step !== "password" && code.trim().length < 6)}
              className="btn-primary mt-6 w-full"
            >
              {busy ? "Verificando…" : step === "password" ? "Continuar" : step === "setup" ? "Activar y entrar" : "Entrar"}
            </button>
            {step !== "password" && (
              <button type="button" className="mt-3 w-full text-sm text-ink-muted hover:underline" onClick={restart}>Volver</button>
            )}
          </form>
        )}
      </section>
    </main>
  );
}
