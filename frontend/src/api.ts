// Every request goes through here. The header proves it came from this app, not another website.
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, options: { method?: string; body?: unknown; raw?: BodyInit; signal?: AbortSignal } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/api/v1" + path, {
      method: options.method ?? (options.body !== undefined || options.raw ? "POST" : "GET"),
      headers: { "X-EnhanceX": "1", ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: options.raw ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
      signal: options.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "EnhanceX cannot be reached. Check your connection");
  }
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("signed-out"));
    const d = data?.detail;
    throw new ApiError(res.status, typeof d === "string" ? d : Array.isArray(d) ? `${d[0]?.loc?.at(-1) ?? "Input"}: ${d[0]?.msg}` : `Something went wrong (${res.status})`);
  }
  return data as T;
}
export const post = <T = any>(path: string, body: unknown = {}) => api<T>(path, { body });

export type User = { id: string; name: string; email: string; role: "platform_admin" | "company_admin" | "manager" | "employee"; next: string; mfa: boolean; has_keys: boolean; encryption_public_key: string | null; read_only: boolean; company_id: string | null };
export const LAYERS = ["", "Bronze", "Silver", "Gold"];
export const num = (n: number | null | undefined) => (n == null ? "–" : Math.abs(n) >= 1e6 ? Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n) : Intl.NumberFormat("en", { maximumFractionDigits: Math.abs(n) < 10 ? 2 : 1 }).format(n));
export const when = (d: string | number) => new Date(typeof d === "number" ? d * 1000 : d).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
export const size = (b: number) => (b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`);
