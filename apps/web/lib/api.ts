export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8001";

function apiUnreachableMessage(cause: unknown): string {
  const detail = cause instanceof Error ? cause.message : String(cause);
  return `Cannot reach API at ${API_URL} (${detail}). Start services\\api\\run-api.bat and restart npm run dev.`;
}

export type ApiError = {
  error?: { code: string; message: string };
  detail?: { error?: { code: string; message: string } };
};

function apiErrorMessage(body: ApiError | null, fallback: string): string {
  return body?.error?.message ?? body?.detail?.error?.message ?? fallback;
}

export async function apiGet<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(body, res.statusText));
  }
  return res.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(err, res.statusText));
  }
  return res.json() as Promise<T>;
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(err, res.statusText));
  }
  return res.json() as Promise<T>;
}

export async function apiDelete<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method: "DELETE" });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(err, res.statusText));
  }
  return res.json() as Promise<T>;
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    });
  } catch (cause) {
    throw new Error(apiUnreachableMessage(cause));
  }
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(err, res.statusText));
  }
  return res.json() as Promise<T>;
}