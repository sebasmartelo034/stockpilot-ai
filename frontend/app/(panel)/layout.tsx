"use client";

import { Sidebar } from "@/components/Sidebar";
import { useSession } from "@/hooks/useSession";
import { SessionContext } from "@/hooks/sessionContext";

export default function PanelLayout({ children }: { children: React.ReactNode }) {
  const { user, error, logout } = useSession();

  if (error) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <p role="alert" className="panel max-w-md p-6 text-sm text-danger">{error}</p>
      </main>
    );
  }
  if (!user) {
    return <main className="flex min-h-screen items-center justify-center text-sm text-ink-muted">Cargando…</main>;
  }

  return (
    <SessionContext.Provider value={user}>
      <div className="md:flex">
        <Sidebar user={user} onLogout={logout} />
        <main className="min-w-0 flex-1 px-4 py-8 md:px-10">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>
    </SessionContext.Provider>
  );
}
