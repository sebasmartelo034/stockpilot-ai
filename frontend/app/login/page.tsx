"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { LogoMark } from "@/components/Logo";
import { api, ApiError } from "@/services/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No fue posible iniciar sesión.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen md:grid-cols-[1fr_minmax(380px,480px)]">
      <section className="relative hidden overflow-hidden bg-navy md:block">
        <div className="absolute -right-40 top-1/2 -translate-y-1/2 opacity-[0.12]">
          <LogoMark size={720} />
        </div>
        <div className="relative flex h-full flex-col justify-end p-14 text-white">
          <h1 className="max-w-md text-3xl font-bold tracking-tight">
            Cada factura de compra, revisada línea por línea antes de llegar a Siigo.
          </h1>
          <p className="mt-4 max-w-md text-base text-navy-300">
            StockPilot lee el documento, reconoce tus productos y te pregunta cuando algo no cuadra. Tú apruebas.
          </p>
        </div>
      </section>

      <section className="flex items-center justify-center bg-white px-6 py-12">
        <form onSubmit={submit} className="w-full max-w-sm" noValidate>
          <div className="mb-10 flex items-center gap-2.5 md:hidden">
            <LogoMark tone="dark" />
            <span className="text-lg font-bold">StockPilot AI</span>
          </div>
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

          {error && (
            <p role="alert" className="mt-4 rounded-md bg-danger-50 px-3 py-2 text-sm text-danger">{error}</p>
          )}

          <button type="submit" disabled={busy || !email || !password} className="btn-primary mt-6 w-full">
            {busy ? "Verificando…" : "Iniciar sesión"}
          </button>
        </form>
      </section>
    </main>
  );
}
