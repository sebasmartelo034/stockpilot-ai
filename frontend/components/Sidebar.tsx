"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import type { User } from "@/types/api";

type Item = { label: string; href: string; also?: string[] };

const GROUPS: { title: string | null; items: Item[] }[] = [
  { title: null, items: [{ label: "Dashboard", href: "/" }] },
  {
    title: "Ventas inteligentes",
    items: [
      { label: "Nueva venta", href: "/ventas/nueva" },
      { label: "Ventas pendientes", href: "/ventas/pendientes", also: ["/ventas/venta", "/ventas/ficha"] },
      { label: "Historial de ventas", href: "/ventas/historial" },
      { label: "Clientes", href: "/ventas/clientes" },
      { label: "Configuración de ventas", href: "/ventas/configuracion" },
    ],
  },
  {
    title: "Compras",
    items: [
      { label: "Nueva factura", href: "/nueva" },
      { label: "Facturas procesadas", href: "/procesadas" },
      { label: "Pendientes de revisión", href: "/pendientes", also: ["/factura"] },
      { label: "Productos", href: "/productos" },
      { label: "Actualización de precios", href: "/precios" },
    ],
  },
  {
    title: "General",
    items: [
      { label: "Historial de operaciones", href: "/historial" },
      { label: "Configuración", href: "/configuracion" },
      { label: "Seguridad de la cuenta", href: "/seguridad" },
      { label: "Conexión con Siigo", href: "/siigo" },
    ],
  },
];

function isActive(path: string, it: Item): boolean {
  if (it.href === "/") return path === "/";
  return path === it.href || path.startsWith(`${it.href}/`) || (it.also ?? []).some((a) => path.startsWith(a));
}

export function Sidebar({ user, onLogout }: { user: User; onLogout: () => void }) {
  const path = usePathname();
  return (
    <aside className="flex w-full flex-col bg-navy text-white md:sticky md:top-0 md:h-screen md:w-64">
      <div className="px-5 py-5">
        <Logo />
      </div>
      <nav aria-label="Principal" className="flex-1 overflow-x-auto px-3 pb-3 md:overflow-visible">
        <div className="flex gap-4 md:flex-col md:gap-5">
          {GROUPS.map((g) => (
            <div key={g.title ?? "inicio"}>
              {g.title && <p className="mb-1 hidden px-3 text-xs font-semibold uppercase tracking-wide text-navy-300 md:block">{g.title}</p>}
              <ul className="flex gap-1 md:flex-col">
                {g.items.map((it) => {
                  const active = isActive(path, it);
                  return (
                    <li key={it.href}>
                      <Link
                        href={it.href}
                        aria-current={active ? "page" : undefined}
                        className={`block whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                          active ? "bg-pilot text-white" : "text-white/85 hover:bg-navy-800"
                        }`}
                      >
                        {it.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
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
