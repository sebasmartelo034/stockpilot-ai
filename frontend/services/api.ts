// Cliente HTTP del backend. Solo usa la cookie de sesión httpOnly; no maneja secretos.
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

function messageFrom(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (Array.isArray(detail)) return "Revisa los datos ingresados.";
  if (status === 413) return "El archivo es demasiado grande.";
  return `El servidor respondió con un error (${status}).`;
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`${BASE}/api${path}`, { ...init, credentials: "include" });
  } catch {
    throw new ApiError(0, "No hay conexión con el servidor de StockPilot.");
  }
}

async function parse<T>(res: Response, path = ""): Promise<T> {
  // Sesión vencida (inactividad o cerrada desde otro equipo): volver al inicio de sesión.
  if (res.status === 401 && !path.startsWith("/auth/") && typeof window !== "undefined" && window.location.pathname !== "/login") {
    window.location.assign("/login");
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, messageFrom(body?.detail, res.status), body?.detail);
  return body as T;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await send(path, { ...init, headers: { "Content-Type": "application/json", ...(init.headers ?? {}) } });
  return parse<T>(res, path);
}

export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  return parse<T>(await send(path, { method: "POST", body: form }), path);
}

/** Descarga un archivo autenticado y lo guarda con su nombre. */
export async function apiDownload(path: string, fallbackName: string): Promise<void> {
  const res = await send(path, { method: "GET" });
  if (!res.ok) {
    await parse(res, path);
    return;
  }
  const disposition = res.headers.get("content-disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disposition);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = match?.[1] ?? fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const post = <T,>(path: string, body?: unknown) => api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
export const patch = <T,>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const put = <T,>(path: string, body: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });
