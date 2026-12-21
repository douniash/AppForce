"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiDelete, apiGet, apiPost } from "@/lib/api";

type Channel = {
  id: string;
  kind: string;
  name: string;
  target_url: string;
  enabled: boolean;
  last_status: string | null;
  last_error: string | null;
};

export function ChannelsForm() {
  const [rows, setRows] = useState<Channel[]>([]);
  const [kind, setKind] = useState("webhook");
  const [name, setName] = useState("");
  const [targetUrl, setTargetUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setRows(await apiGet<Channel[]>("/notification-channels"));
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load channels"));
  }, [load]);

  async function onAdd(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost("/notification-channels", { kind, name, target_url: targetUrl });
      setName("");
      setTargetUrl("");
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save channel");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h3>External channels</h3>
      <p className="muted">
        Paste a webhook URL you already have. Slack, Teams, and Telegram use the same URL field. AppForge does not create
        those accounts or tokens.
      </p>
      {error && <p className="error">{error}</p>}
      <form className="factory-task-row" onSubmit={(event) => void onAdd(event)}>
        <select value={kind} onChange={(event) => setKind(event.target.value)}>
          <option value="webhook">Webhook</option>
          <option value="slack">Slack</option>
          <option value="teams">Teams</option>
          <option value="telegram">Telegram</option>
        </select>
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Channel name" required />
        <input
          value={targetUrl}
          onChange={(event) => setTargetUrl(event.target.value)}
          placeholder="https://..."
          required
        />
        <button type="submit" disabled={busy}>
          Add channel
        </button>
      </form>
      {rows.length === 0 && <p className="muted">No external channels yet.</p>}
      <ul className="notification-list">
        {rows.map((row) => (
          <li key={row.id} className="card">
            <div className="factory-task-row">
              <strong>{row.name}</strong>
              <span className="chip chip-soft">{row.kind}</span>
              {row.last_status && <span className="pill pill-warn">{row.last_status}</span>}
            </div>
            <p className="muted">{row.target_url}</p>
            {row.last_error && <p className="error">{row.last_error}</p>}
            <div className="factory-task-row">
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  void apiPost(`/notification-channels/${row.id}/test`, {})
                    .then(load)
                    .catch((cause) => setError(cause instanceof Error ? cause.message : "Test failed"))
                }
              >
                Send test
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  void apiDelete(`/notification-channels/${row.id}`)
                    .then(load)
                    .catch((cause) => setError(cause instanceof Error ? cause.message : "Delete failed"))
                }
              >
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
