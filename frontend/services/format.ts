const cop = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 2 });
const dt = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" });

export const money = (v: number | null | undefined) => (v === null || v === undefined ? "—" : cop.format(v));
export const dateTime = (v: string | null | undefined) => (v ? dt.format(new Date(v)) : "—");

const ACTIONS: Record<string, string> = {
  "auth.login": "Inicio de sesión",
  "auth.logout": "Cierre de sesión",
  "auth.login_failed": "Intento de inicio de sesión fallido",
  "siigo.credentials_updated": "Credenciales de Siigo actualizadas",
  "siigo.connection_test": "Prueba de conexión con Siigo",
};
export const actionLabel = (a: string) => ACTIONS[a] ?? a;
