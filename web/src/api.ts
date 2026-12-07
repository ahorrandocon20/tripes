import type { Place, Query, SearchResult } from "./types";

export const fetchPlaces = async (): Promise<Place[]> => {
  const res = await fetch("/api/places");
  if (!res.ok) throw new Error(`no pude cargar los lugares (${res.status})`);
  return res.json();
};

type Handlers = { onLog: (line: string) => void; signal: AbortSignal };

const errorOf = (data: unknown, fallback: string) =>
  typeof data === "object" && data !== null && "error" in data && typeof data.error === "string" ? data.error : fallback;

export const searchStream = async (query: Query, { onLog, signal }: Handlers): Promise<SearchResult> => {
  const res = await fetch("/api/search/stream", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ ...query, return_date: query.return_date || null }),
    signal,
  });
  if (!res.ok || !res.body) {
    const data: unknown = await res.json().catch(() => null);
    throw new Error(errorOf(data, `el servidor respondió ${res.status}`));
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = block.match(/^event: (.+)$/m)?.[1];
      const raw = block.match(/^data: (.+)$/m)?.[1];
      if (!event || !raw) continue;
      const data: unknown = JSON.parse(raw);
      if (event === "log") onLog(typeof data === "object" && data !== null && "line" in data ? String(data.line) : "");
      if (event === "error") throw new Error(errorOf(data, "la búsqueda falló"));
      if (event === "result") return data as SearchResult;
    }
  }
  throw new Error("la conexión se cortó antes del resultado");
};
