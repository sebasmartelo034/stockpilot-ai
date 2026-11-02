"use client";

import { PageHeader } from "@/components/PageHeader";
import { SalesList } from "@/features/sales/SalesList";

export default function SalesHistoryPage() {
  return (
    <>
      <PageHeader
        title="Historial de ventas"
        description="Ventas registradas en el POS (con su número de documento) y ventas canceladas en StockPilot."
      />
      <SalesList search statuses="registrada,cancelada" emptyTitle="Aún no hay ventas registradas" emptyText="Cuando registres una venta en el POS y escribas su número, aparecerá aquí." />
    </>
  );
}
