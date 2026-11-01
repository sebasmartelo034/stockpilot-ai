"use client";

import Link from "next/link";
import { InvoiceList } from "@/components/InvoiceList";
import { PageHeader } from "@/components/PageHeader";

export default function PendingPage() {
  return (
    <>
      <PageHeader
        title="Pendientes de revisión"
        description="Facturas cargadas que aún no se han procesado, que tienen dudas por resolver o que están listas para aprobar."
        actions={<Link href="/nueva" className="btn-primary">Cargar factura</Link>}
      />
      <InvoiceList
        statuses="uploaded,extracting,needs_review,ready,failed"
        emptyTitle="No hay facturas pendientes"
        emptyText={<>Carga una factura en <Link className="text-pilot underline" href="/nueva">Nueva factura</Link> para empezar.</>}
      />
    </>
  );
}
