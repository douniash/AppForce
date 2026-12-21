"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiDelete, apiGet, apiPut } from "@/lib/api";

type Secret = {
  name: string;
  scope: string;
  backend: string;
  set: boolean;
  updated_at: string | null;
};

export default function VaultPage() {
  const [rows, setRows] = useState<Secret[]>([]);
  const [name, setName] = useState("");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setRows(await apiGet<Secret[]>("/vault"));
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load vault"));
  }, [load]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPut(`/vault/${encodeURIComponent(name)}`, { value, scope: "vault" });
      setName("");
      setValue("");
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save secret");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h2>Vault</h2>
      <p className="muted">Named secrets stay in the Windows credential store. The list shows names only. Values are never returned.</p>
      {error && <p className="error">{error}</p>}
      <form className="card factory-task-row" onSubmit={(event) => void onSave(event)}>
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="secret_name" required />
        <input
          type="password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="Value"
          required
        />
        <button type="submit" disabled={busy}>
          Save secret
        </button>
      </form>
      {rows.length === 0 && <p className="muted">No named secrets yet.</p>}
      <ul className="notification-list">
        {rows.map((row) => (
          <li key={row.name} className="card factory-task-row">
            <strong>{row.name}</strong>
            <span className="chip chip-soft">{row.scope}</span>
            <span className={row.set ? "pill ok" : "pill bad"}>{row.set ? "set" : "missing"}</span>
            <button
              type="button"
              className="secondary"
              onClick={() =>
                void apiDelete(`/vault/${encodeURIComponent(row.name)}`)
                  .then(load)
                  .catch((cause) => setError(cause instanceof Error ? cause.message : "Delete failed"))
              }
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
