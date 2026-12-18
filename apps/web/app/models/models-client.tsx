"use client";

import { useState } from "react";
import { apiPost, apiPut } from "@/lib/api";

export function ModelsClient({ anthropicSet }: { anthropicSet: boolean }) {
  const [key, setKey] = useState("");
  const [ping, setPing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function saveKey(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiPut("/secrets/anthropic_api_key", { value: key });
      setKey("");
      setPing("Key saved. Run Ping below.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function runPing() {
    setError(null);
    setPing(null);
    try {
      const result = await apiPost<{ reply: string; model: string }>("/models/ping");
      setPing(`${result.model}: ${result.reply}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ping failed");
    }
  }

  return (
    <div className="card">
      <h3>Ping (Haiku)</h3>
      {!anthropicSet && (
        <form onSubmit={saveKey}>
          <div className="field">
            <label htmlFor="anthropic">Anthropic API key</label>
            <input
              id="anthropic"
              type="password"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              autoComplete="off"
              placeholder="sk-ant-…"
            />
          </div>
          <button type="submit" disabled={saving || !key}>
            Save key
          </button>
        </form>
      )}
      <p style={{ marginTop: "1rem" }}>
        <button type="button" className="secondary" onClick={() => void runPing()}>
          Ping provider
        </button>
      </p>
      {ping && <p className="ok">{ping}</p>}
      {error && <p className="error">{error}</p>}
    </div>
  );
}