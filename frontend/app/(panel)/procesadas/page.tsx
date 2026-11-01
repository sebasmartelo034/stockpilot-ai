"use client";

import { InvoiceList } from "@/components/InvoiceList";
import { PageHeader } from "@/components/PageHeader";

export default function ProcessedPage() {
  return (
    <>
      <PageHeader
        title="Facturas procesadas"
        description="Facturas aprobadas (con sus archivos para Siigo), registradas en Siigo o rechazadas."
      />
      <InvoiceList
        statuses="approved,registered,rejected"
        emptyTitle="Aún no hay facturas procesadas"
        emptyText="Cuando apruebes una factura aparecerá aquí con su guía de registro para Siigo."
      />
    </>
  );
}
