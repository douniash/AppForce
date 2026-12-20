"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Repository = {
  connected: boolean;
  origin: string | null;
  github_owner: string | null;
  github_repo: string | null;
  remote_url: string | null;
};

type Intelligence = {
  report: {
    file_count?: number;
    modules?: string[];
    endpoints?: string[];
    tests?: string[];
    known_issues?: string[];
    schemas?: string[];
  } | null;
};

export function RepositoryPanel({ projectId }: { projectId: string }) {
  const [repo, setRepo] = useState<Repository | null>(null);
  const [intel, setIntel] = useState<Intelligence["report"]>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [repository, intelligence] = await Promise.all([
      apiGet<Repository>(`/projects/${projectId}/repository`),
      apiGet<Intelligence>(`/projects/${projectId}/intelligence`),
    ]);
    setRepo(repository);
    setIntel(intelligence.report);
  }, [projectId]);

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : "Load failed"));
  }, [load]);

  async function connect(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/projects/${projectId}/repository`, { repo: value.trim() });
      setValue("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connect failed");
    } finally {
      setBusy(false);
    }
  }

  async function rescan() {
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<Intelligence>(`/projects/${projectId}/intelligence`, {});
      setIntel(result.report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card repository-panel">
      <h3>Repository</h3>
      {repo?.connected ? (
        <p>
          {repo.github_owner}/{repo.github_repo}
          <span className="muted"> · {repo.origin === "connected" ? "connected" : "created by AppForge"}</span>
        </p>
      ) : (
        <p className="muted">No repository is connected yet.</p>
      )}
      {repo?.origin !== "connected" && (
        <form onSubmit={connect}>
          <div className="field">
            <label htmlFor="connect-repo">Connect existing repository</label>
            <input
              id="connect-repo"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              placeholder="owner/name"
            />
          </div>
          <button type="submit" disabled={busy || !value.trim()}>
            {busy ? "Connecting…" : "Connect"}
          </button>
        </form>
      )}
      {repo?.connected && (
        <p>
          <button type="button" className="secondary" disabled={busy} onClick={() => void rescan()}>
            Scan repository
          </button>
        </p>
      )}
      {intel && (
        <div className="intel-report">
          <p>
            {intel.file_count ?? 0} files · {(intel.modules ?? []).length} modules · {(intel.tests ?? []).length} tests
          </p>
          {(intel.endpoints ?? []).length > 0 && (
            <p className="muted">Endpoints: {(intel.endpoints ?? []).slice(0, 8).join(", ")}</p>
          )}
          {(intel.known_issues ?? []).length > 0 && (
            <p className="muted">Known issues: {(intel.known_issues ?? []).slice(0, 5).join("; ")}</p>
          )}
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
