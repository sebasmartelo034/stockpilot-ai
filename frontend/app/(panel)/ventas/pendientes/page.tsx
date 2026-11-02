"use client";

import Link from "next/link";
import { PageHeader } from "@/components/PageHeader";
import { SalesList } from "@/features/sales/SalesList";

export default function PendingSalesPage() {
  return (
    <>
      <PageHeader
        title="Ventas pendientes"
        description="Ventas con información por completar, listas para aprobar o aprobadas que aún no tienen número de documento del POS."
        actions={<Link href="/ventas/nueva" className="btn-primary">Nueva venta</Link>}
      />
      <SalesList
        statuses="pendiente_informacion,pendiente_aprobacion,aprobada"
        emptyTitle="No hay ventas pendientes"
        emptyText={<>Prepara una en <Link className="text-pilot underline" href="/ventas/nueva">Nueva venta</Link>.</>}
      />
    </>
  );
}
