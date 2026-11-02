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
  "sale.created": "Venta preparada",
  "sale.customer_set": "Cliente asignado a una venta",
  "sale.line_added": "Producto agregado a una venta",
  "sale.line_edited": "Línea de venta corregida",
  "sale.line_removed": "Línea de venta quitada",
  "sale.payments_set": "Pagos de una venta actualizados",
  "sale.notes_edited": "Observaciones de venta editadas",
  "sale.approved": "Venta aprobada",
  "sale.reopened": "Venta reabierta",
  "sale.registered": "Venta registrada en el POS",
  "sale.cancelled": "Venta cancelada",
  "customer.created": "Cliente creado",
  "customer.updated": "Cliente actualizado",
  "customer.imported": "Clientes importados desde Siigo",
  "settings.sales_updated": "Configuración de ventas actualizada",
  "auth.mfa_enabled": "Verificación en dos pasos activada",
  "auth.recovery_code_used": "Ingreso con código de recuperación",
  "auth.recovery_codes_regenerated": "Códigos de recuperación renovados",
  "auth.password_changed": "Contraseña cambiada",
  "auth.password_change_failed": "Intento fallido de cambio de contraseña",
  "auth.sessions_revoked": "Sesiones cerradas en otros equipos",
};
export const actionLabel = (a: string) => ACTIONS[a] ?? a;

export const EXPORT_LABEL: Record<string, string> = {
  association_guide: "Guía de registro",
  new_products: "Productos nuevos",
  price_update: "Actualización de precios",
};

export const SALE_STATUS_LABEL: Record<string, string> = {
  pendiente_informacion: "Pendiente de información",
  pendiente_aprobacion: "Pendiente de aprobación",
  aprobada: "Aprobada, por registrar en el POS",
  registrada: "Registrada en el POS",
  cancelada: "Cancelada",
};

export const SALE_STATUS_TONE: Record<string, "ok" | "warn" | "danger" | "neutral" | "info"> = {
  pendiente_informacion: "warn",
  pendiente_aprobacion: "info",
  aprobada: "info",
  registrada: "ok",
  cancelada: "neutral",
};

/** Convierte lo que escribe el usuario ("12.000", "12000", "12,5") a número para la API. */
export function toApiNumber(v: string): string | null {
  const s = v.trim().replace(/\s|\$/g, "");
  if (!s) return null;
  if (/^\d{1,3}(\.\d{3})+$/.test(s)) return s.replace(/\./g, "");
  if (/^\d{1,3}(\.\d{3})+,\d+$/.test(s)) return s.replace(/\./g, "").replace(",", ".");
  return s.replace(",", ".");
}

export function newKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(16)}-${Math.random().toString(16).slice(2)}`;
}
