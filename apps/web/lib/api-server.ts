import { cookies } from "next/headers";
import { API_ORIGIN, type ApiError } from "./api";

function apiErrorMessage(body: ApiError | null, fallback: string): string {
  return body?.error?.message ?? body?.detail?.error?.message ?? fallback;
}

export async function apiGet<T>(path: string): Promise<T> {
  const cookieStore = await cookies();
  const cookie = cookieStore
    .getAll()
    .map((item) => `${item.name}=${item.value}`)
    .join("; ");
  let res: Response;
  try {
    res = await fetch(`${API_ORIGIN}${path}`, {
      cache: "no-store",
      headers: cookie ? { cookie } : undefined,
    });
  } catch (cause) {
    const detail = cause instanceof Error ? cause.message : String(cause);
    throw new Error(`Cannot reach API at ${API_ORIGIN} (${detail}). Start services\\api\\run-api.bat and restart npm run dev.`);
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiError | null;
    throw new Error(apiErrorMessage(body, res.statusText));
  }
  return res.json() as Promise<T>;
}
