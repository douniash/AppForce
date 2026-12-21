import { API_URL, type ApiError } from "./api";

export type AnalystStreamEvent =
  | { type: "status"; phase: string }
  | { type: "delta"; text: string }
  | { type: "complete"; project_status: string; version: unknown }
  | { type: "error"; code?: string; message: string };

function parseSseBlock(block: string): AnalystStreamEvent | null {
  const dataLine = block.split("\n").find((l) => l.startsWith("data:"));
  if (!dataLine) return null;
  try {
    return JSON.parse(dataLine.slice(5).trim()) as AnalystStreamEvent;
  } catch {
    return null;
  }
}

export async function apiPostAnalystStream(
  path: string,
  body: unknown,
  onEvent: (event: AnalystStreamEvent) => void,
): Promise<void> {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "include",
  });
  if (res.status === 401 && typeof window !== "undefined" && window.location.pathname !== "/login") {
    window.location.assign("/login");
  }

  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as ApiError | null;
    const msg =
      err?.error?.message ??
      err?.detail?.error?.message ??
      res.statusText;
    throw new Error(msg);
  }

  if (!res.body) {
    throw new Error("Streaming not supported by the browser");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const ev = parseSseBlock(part);
      if (ev) onEvent(ev);
    }
  }
  if (buffer.trim()) {
    const ev = parseSseBlock(buffer);
    if (ev) onEvent(ev);
  }
}

/** Show user-friendly text while JSON streams in. */
export function livePreviewFromStream(buffer: string): string {
  const match = buffer.match(/"message"\s*:\s*"((?:[^"\\]|\\.)*)/);
  if (match?.[1]) {
    return match[1]
      .replace(/\\n/g, "\n")
      .replace(/\\"/g, '"')
      .replace(/\\t/g, "\t");
  }
  if (buffer.length > 30) {
    return "Analyst is preparing your next questions…";
  }
  return "Analyst is thinking…";
}