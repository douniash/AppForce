export const API_ORIGIN = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8001";
export const API_URL = typeof window === "undefined" ? API_ORIGIN : "/api-proxy";

function apiUnreachableMessage(cause: unknown): string {
  const detail = cause instanceof Error ? cause.message : String(cause);
  return `Cannot reach API at ${API_ORIGIN} (${detail}). Start services\\api\\run-api.bat and restart npm run dev.`;
}

export type ApiError = {
  error?: { code: string; message: string };
  detail?: { error?: { code: string; message: string } };
};

function apiErrorMessage(body: ApiError | null, fallback: string): string {
  return body?.error?.message ?? body?.detail?.error?.message ?? fallback;
}

function redirectIfSignedOut(res: Response): void {
  if (typeof window === "undefined" || res.status !== 401) return;
  if (window.location.pathname !== "/login") {
    window.location.assign("/login");
  }
}

async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${API_URL}${path}`, {
      ...init,
      cache: "no-store",
      credentials: "include",
    });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
}

async function readJson<T>(res: Response, fallback: string): Promise<T> {
  redirectIfSignedOut(res);
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(body, fallback));
  }
  return res.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await apiFetch(path);
  return readJson<T>(res, res.statusText);
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: "POST",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  return readJson<T>(res, res.statusText);
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return readJson<T>(res, res.statusText);
}

export async function apiUpload<T>(path: string, body: Blob, contentType: string): Promise<T> {
  const res = await apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": contentType },
    body,
  });
  return readJson<T>(res, res.statusText);
}

export async function apiBlob(path: string): Promise<Blob> {
  const res = await apiFetch(path);
  redirectIfSignedOut(res);
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(body, res.statusText));
  }
  return res.blob();
}

export async function apiDelete<T>(path: string): Promise<T> {
  const res = await apiFetch(path, { method: "DELETE" });
  return readJson<T>(res, res.statusText);
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return readJson<T>(res, res.statusText);
}
