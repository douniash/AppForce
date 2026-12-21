"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Item = {
  key: string;
  kind: string;
  name: string;
  summary: string;
  installed: boolean;
};

export default function MarketplacePage() {
  const [rows, setRows] = useState<Item[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    setRows(await apiGet<Item[]>("/marketplace"));
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load marketplace"));
  }, [load]);

  async function install(key: string) {
    setBusy(key);
    setError(null);
    try {
      await apiPost(`/marketplace/${key}/install`, {});
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Install failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <h2>Marketplace</h2>
      <p className="muted">Local catalog for this workspace. Install adds the item to the registry. Nothing is downloaded from the internet.</p>
      {error && <p className="error">{error}</p>}
      <div className="agent-card-grid">
        {rows.map((row) => (
          <article key={row.key} className="card">
            <p className="studio-eyebrow">{row.kind}</p>
            <h3>{row.name}</h3>
            <p>{row.summary}</p>
            {row.installed ? (
              <span className="pill ok">Installed</span>
            ) : (
              <button type="button" disabled={busy === row.key} onClick={() => void install(row.key)}>
                Install
              </button>
            )}
          </article>
        ))}
      </div>
    </>
  );
}
