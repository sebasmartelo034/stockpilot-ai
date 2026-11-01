"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import type { User } from "@/types/api";

const ITEMS: { label: string; href: string }[] = [
  { label: "Dashboard", href: "/" },
  { label: "Nueva factura", href: "/nueva" },
  { label: "Facturas procesadas", href: "/procesadas" },
  { label: "Pendientes de revisión", href: "/pendientes" },
  { label: "Productos", href: "/productos" },
  { label: "Actualización de precios", href: "/precios" },
  { label: "Historial de operaciones", href: "/historial" },
  { label: "Configuración", href: "/configuracion" },
  { label: "Conexión con Siigo", href: "/siigo" },
];

export function Sidebar({ user, onLogout }: { user: User; onLogout: () => void }) {
  const path = usePathname();
  return (
    <aside className="flex w-full flex-col bg-navy text-white md:sticky md:top-0 md:h-screen md:w-64">
      <div className="px-5 py-5">
        <Logo />
      </div>
      <nav aria-label="Principal" className="flex-1 overflow-x-auto px-3 pb-3 md:overflow-visible">
        <ul className="flex gap-1 md:flex-col">
          {ITEMS.map((it) => {
            const active = it.href === "/" ? path === "/" : path.startsWith(it.href) || (it.href === "/pendientes" && path.startsWith("/factura"));
            return (
              <li key={it.href}>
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
