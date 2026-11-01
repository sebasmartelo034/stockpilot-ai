"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import type { User } from "@/types/api";

type Item = { label: string; href?: string; phase?: number };

// Las secciones sin `href` aún no existen: se muestran sin enlace, con la fase en que llegan.
const ITEMS: Item[] = [
  { label: "Dashboard", href: "/" },
  { label: "Nueva factura", phase: 3 },
  { label: "Facturas procesadas", phase: 5 },
  { label: "Pendientes de revisión", phase: 5 },
  { label: "Productos", phase: 4 },
  { label: "Actualización de precios", phase: 6 },
  { label: "Historial de operaciones", phase: 5 },
  { label: "Configuración", phase: 4 },
  { label: "Conexión con Siigo", href: "/siigo" },
];

export function Sidebar({ user, onLogout }: { user: User; onLogout: () => void }) {
  const path = usePathname();
  return (
    <aside className="flex w-full flex-col bg-navy text-white md:h-screen md:w-64 md:sticky md:top-0">
      <div className="px-5 py-5">
        <Logo />
      </div>
      <nav aria-label="Principal" className="flex-1 overflow-x-auto px-3 pb-3 md:overflow-visible">
        <ul className="flex gap-1 md:flex-col">
          {ITEMS.map((it) => {
            const active = it.href && (it.href === "/" ? path === "/" : path.startsWith(it.href));
            if (!it.href) {
              return (
                <li key={it.label}>
                  <span
                    className="flex items-center justify-between whitespace-nowrap rounded-md px-3 py-2 text-sm text-navy-300/70"
                    title={`Disponible en la fase ${it.phase}`}
                  >
                    {it.label}
                    <span className="ml-3 rounded bg-navy-800 px-1.5 text-xs text-navy-300">Fase {it.phase}</span>
                  </span>
                </li>
              );
            }
            return (
              <li key={it.label}>
                <Link
                  href={it.href}
                  aria-current={active ? "page" : undefined}
                  className={`block whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                    active ? "bg-pilot text-white" : "text-white/85 hover:bg-navy-800"
                  }`}
                >
                  {it.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="hidden border-t border-navy-700 px-5 py-4 md:block">
        <p className="truncate text-sm font-medium">{user.full_name}</p>
        <p className="truncate text-xs text-navy-300">{user.email}</p>
        <button onClick={onLogout} className="mt-3 text-sm text-navy-300 underline-offset-4 hover:text-white hover:underline">
          Cerrar sesión
        </button>
      </div>
    </aside>
  );
}
