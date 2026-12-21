"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiDelete, apiGet, apiPost } from "@/lib/api";

type TokenRow = {
  id: string;
  name: string;
  token_prefix: string;
  created_at: string;
  last_used_at: string | null;
};

type CreatedToken = TokenRow & { token: string };

export function ApiTokensForm() {
  const [tokens, setTokens] = useState<TokenRow[]>([]);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void apiGet<TokenRow[]>("/api-tokens")
      .then(setTokens)
      .catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load API tokens"));
  }, []);

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const created = await apiPost<CreatedToken>("/api-tokens", { name });
      setFresh(created.token);
      setName("");
      setTokens((current) => [created, ...current]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create token");
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke(id: string) {
    setError(null);
    try {
      await apiDelete(`/api-tokens/${id}`);
      setTokens((current) => current.filter((row) => row.id !== id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not revoke token");
    }
  }

  return (
    <div className="card auth-settings">
      <h3>Public API</h3>
      <p className="muted">
        Create a personal token for scripts. Send it as <code>Authorization: Bearer af_...</code> to{" "}
        <code>/v1/me</code> and <code>/v1/projects</code>. The token keeps your team role. It is shown once.
      </p>
      {error ? <p className="error">{error}</p> : null}
      {fresh ? (
        <p className="break-all">
          Token: <code>{fresh}</code>
        </p>
      ) : null}
      {tokens.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Prefix</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {tokens.map((row) => (
              <tr key={row.id}>
                <td>{row.name}</td>
                <td>
                  <code>{row.token_prefix}</code>
                </td>
                <td>
                  <button type="button" className="secondary" onClick={() => void onRevoke(row.id)}>
                    Revoke
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">No active tokens.</p>
      )}
      <form onSubmit={onCreate}>
        <label>
          Token name
          <input value={name} onChange={(event) => setName(event.target.value)} required />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Creating…" : "Create token"}
        </button>
      </form>
    </div>
  );
}
