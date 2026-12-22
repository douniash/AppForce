export function readableAgentText(text: string): string {
  const trimmed = text.trim();
  if (!trimmed.startsWith("{") || (!trimmed.includes('"reply"') && !trimmed.includes('"steps"'))) {
    return text;
  }
  try {
    const data = JSON.parse(trimmed) as { reply?: unknown; resolution?: unknown };
    const reply = typeof data.reply === "string" ? data.reply.trim() : "";
    const resolution = typeof data.resolution === "string" ? data.resolution.trim() : "";
    if (reply || resolution) return reply || resolution;
  } catch {
    const reply = jsonStringField(trimmed, "reply") || jsonStringField(trimmed, "resolution");
    if (reply) return reply;
  }
  return "The agent reply could not be shown as plain text.";
}

export function readableParagraphs(text: string): string[] {
  return readableAgentText(text)
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean);
}

function jsonStringField(raw: string, key: string): string | null {
  const marker = `"${key}"`;
  const start = raw.indexOf(marker);
  if (start < 0) return null;
  const colon = raw.indexOf(":", start + marker.length);
  if (colon < 0) return null;
  const quote = raw.indexOf('"', colon + 1);
  if (quote < 0) return null;
  let value = "";
  for (let index = quote + 1; index < raw.length; index += 1) {
    const char = raw[index];
    if (char === '"') return value.trim() || null;
    if (char === "\\" && index + 1 < raw.length) {
      const next = raw[index + 1];
      const mapped = next === "n" ? "\n" : next === "t" ? "\t" : next === '"' || next === "\\" ? next : next;
      value += mapped;
      index += 1;
      continue;
    }
    value += char;
  }
  return value.trim() || null;
}
