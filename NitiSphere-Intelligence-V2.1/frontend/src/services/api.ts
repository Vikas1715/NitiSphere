const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

let tokenGetter: () => Promise<string | null> = async () => null;
let onUnauthorized: () => void = () => {};
export const setTokenGetter = (fn: () => Promise<string | null>) => { tokenGetter = fn; };
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn; };

export function errorMessage(body: any, status: number): string {
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e: any) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  if (status >= 500) return "The server hit an error. Your saved work is safe; please try again.";
  return "Request failed";
}

async function request(method: string, path: string, body?: any, isForm = false): Promise<Response> {
  const token = await tokenGetter();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  let res: Response | undefined;
  // Idempotent GETs are retried on network failure and 502/503/504 (a sleeping free-tier backend answers like that while
  // it wakes up). Writes are never retried, to avoid duplicate side effects.
  const attempts = method === "GET" ? 3 : 1;
  for (let i = 0; i < attempts; i++) {
    try {
      res = await fetch(`${BASE}${path}`, { method, headers, body: body === undefined ? undefined : isForm ? body : JSON.stringify(body) });
    } catch {
      res = undefined;
    }
    if (res && ![502, 503, 504].includes(res.status)) break;
    if (i < attempts - 1) await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
  }
  if (!res) throw new ApiError("Cannot reach the server. Check your connection (the free-tier backend may be waking up - retry in a minute).", 0);
  if (res.status === 401) onUnauthorized();
  if (!res.ok) {
    let j: any = null;
    try { j = await res.json(); } catch { /* ignore */ }
    throw new ApiError(errorMessage(j, res.status), res.status);
  }
  return res;
}

const json = async (r: Response) => r.json();
export const api = {
  get: <T = any>(p: string): Promise<T> => request("GET", p).then(json),
  post: <T = any>(p: string, b: any = {}): Promise<T> => request("POST", p, b).then(json),
  put: <T = any>(p: string, b: any): Promise<T> => request("PUT", p, b).then(json),
  patch: <T = any>(p: string, b: any = {}): Promise<T> => request("PATCH", p, b).then(json),
  del: <T = any>(p: string): Promise<T> => request("DELETE", p).then(json),
  blob: (p: string): Promise<Blob> => request("GET", p).then((r) => r.blob()),
  uploadOne: <T = any>(p: string, field: string, file: Blob, name: string): Promise<T> => {
    const fd = new FormData(); fd.append(field, file, name);
    return request("POST", p, fd, true).then(json);
  },
  upload: <T = any>(p: string, files: File[]): Promise<T> => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return request("POST", p, fd, true).then(json);
  },
  download: async (p: string, fallbackName: string) => {
    const res = await request("GET", p);
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const m = /filename="?([^";]+)"?/.exec(cd);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = m ? m[1] : fallbackName; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};
export const apiBase = BASE;
