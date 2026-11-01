const cop = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const num = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 4 });
const dt = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" });
const dOnly = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeZone: "UTC" });

const toNum = (v: string | number | null | undefined) => (v === null || v === undefined || v === "" ? null : Number(v));

export const money = (v: string | number | null | undefined) => {
  const n = toNum(v);
  return n === null || Number.isNaN(n) ? "—" : cop.format(n);
};
export const qty = (v: string | number | null | undefined) => {
  const n = toNum(v);
  return n === null || Number.isNaN(n) ? "—" : num.format(n);
};
export const pct = (v: string | number | null | undefined) => {
  const n = toNum(v);
  if (n === null || Number.isNaN(n)) return "—";
  return `${n > 0 ? "+" : ""}${num.format(n)} %`;
};
export const dateTime = (v: string | null | undefined) => (v ? dt.format(new Date(v)) : "—");
export const dateOnly = (v: string | null | undefined) => (v ? dOnly.format(new Date(`${v}T00:00:00Z`)) : "—");

export const STATUS_LABEL: Record<string, string> = {
  uploaded: "Cargada",
  extracting: "Leyendo",
  needs_review: "Con dudas",
  ready: "Lista para aprobar",
  approved: "Aprobada, por registrar en Siigo",
  registered: "Registrada en Siigo",
  rejected: "Rechazada",
  failed: "No se pudo leer",
};

export const STATUS_TONE: Record<string, "ok" | "warn" | "danger" | "neutral" | "info"> = {
  uploaded: "neutral",
  extracting: "info",
  needs_review: "warn",
  ready: "info",
  approved: "info",
  registered: "ok",
  rejected: "neutral",
  failed: "danger",
};

export const SOURCE_LABEL: Record<string, string> = { xml: "XML DIAN", zip: "ZIP DIAN", pdf: "PDF", image: "Foto" };

const ACTIONS: Record<string, string> = {
  "auth.login": "Inicio de sesión",
  "auth.logout": "Cierre de sesión",
  "auth.login_failed": "Intento de inicio de sesión fallido",
  "catalog.imported": "Catálogo de Siigo cargado",
  "invoice.uploaded": "Factura cargada",
  "invoice.processed": "Factura procesada",
  "invoice.extraction_failed": "No se pudo leer una factura",
  "invoice.duplicate_rejected": "Factura duplicada rechazada",
  "invoice.header_edited": "Encabezado de factura corregido",
  "invoice.line_edited": "Línea de factura corregida",
  "invoice.line_product_set": "Producto asociado a una línea",
  "invoice.question_answered": "Duda respondida",
  "invoice.approved": "Factura aprobada",
  "invoice.registered": "Factura registrada en Siigo",
  "invoice.rejected": "Factura rechazada",
  "invoice.reopened": "Factura reabierta",
  "export.downloaded": "Archivo descargado",
  "export.marked_imported": "Archivo marcado como importado en Siigo",
  "price.approve": "Precio aprobado",
  "price.dismiss": "Precio descartado",
  "price.reset": "Precio devuelto a sugerido",
  "price.exported": "Precios exportados para Siigo",
  "settings.updated": "Configuración actualizada",
  "pricing_rule.updated": "Regla de precios actualizada",
  "mapping.deactivated": "Correspondencia eliminada",
};
export const actionLabel = (a: string) => ACTIONS[a] ?? a;

export const EXPORT_LABEL: Record<string, string> = {
  association_guide: "Guía de registro",
  new_products: "Productos nuevos",
  price_update: "Actualización de precios",
};
