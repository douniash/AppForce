"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Message = { id: string; role: string; content: string; created_at: string };
type Item = {
  id: string;
  type: string;
  title: string;
  body: string;
  severity: string;
  sort_order: number;
};

type Version = {
  id: string;
  project_id: string;
  number: number;
  status: string;
  plan_summary: string | null;
  items: Item[];
  messages: Message[];
  can_submit: boolean;
  critical_open_count: number;
};

type Session = {
  project_id: string;
  project_status: string;
  version: Version;
};

type Project = {
  id: string;
  name: string;
  status: string;
  budget_eur: number;
  profiles: { profile_key: string }[];
};

export function RequirementsStudio({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const p = await apiGet<Project>(`/projects/${projectId}`);
    setProject(p);
    const s = await apiPost<Session>(`/projects/${projectId}/requirement-sessions`);
    setSession(s);
  }, [projectId]);

  useEffect(() => {
    void refresh().catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load"),
    );
  }, [refresh]);

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const version = await apiPost<Version>(
        `/requirement-versions/${session.version.id}/messages`,
        { content: draft.trim() },
      );
      setSession({
        ...session,
        project_status: session.project_status,
        version,
      });
      setDraft("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Send failed");
    } finally {
      setBusy(false);
    }
  }

  async function submitPlan() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      await apiPost<Version>(`/requirement-versions/${session.version.id}/submit`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusy(false);
    }
  }

  if (!project || !session) {
    return <p className="muted">{error ? <span className="error">{error}</span> : "Loading…"}</p>;
  }

  const v = session.version;
  const locked = v.status !== "open";

  return (
    <>
      <div className="card">
        <h2>{project.name}</h2>
        <p className="muted">
          Status: <span className="pill">{session.project_status}</span> · Requirements v
          {v.number} · <span className="pill">{v.status}</span>
        </p>
        {v.critical_open_count > 0 && (
          <p className="error">
            {v.critical_open_count} critical open question(s) — answer before submit.
          </p>
        )}
      </div>

      <div className="studio-grid">
        <div className="card">
          <h3>Interview</h3>
          <div className="chat-log">
            {v.messages.map((m) => (
              <div key={m.id} className={`chat-bubble chat-${m.role}`}>
                <span className="chat-role">{m.role}</span>
                <p>{m.content}</p>
              </div>
            ))}
          </div>
          {!locked ? (
            <form onSubmit={sendMessage}>
              <textarea
                className="chat-input"
                rows={3}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Answer the analyst or add detail…"
                disabled={busy}
              />
              <button type="submit" disabled={busy || !draft.trim()}>
                {busy ? "Thinking…" : "Send"}
              </button>
            </form>
          ) : (
            <p className="muted">Version is locked while awaiting or after approval.</p>
          )}
          {error && <p className="error">{error}</p>}
        </div>

        <div className="card">
          <h3>Requirement items</h3>
          {v.items.length === 0 ? (
            <p className="muted">Items appear as the analyst captures them.</p>
          ) : (
            <ul className="req-list">
              {v.items.map((item) => (
                <li key={item.id}>
                  <span className="pill">{item.type}</span>
                  {item.severity === "critical" && (
                    <span className="pill pill-warn">critical</span>
                  )}
                  <strong>{item.title}</strong>
                  <p className="muted">{item.body}</p>
                </li>
              ))}
            </ul>
          )}
          {v.can_submit && (
            <button type="button" onClick={() => void submitPlan()} disabled={busy}>
              Submit for plan approval
            </button>
          )}
        </div>
      </div>

      {v.plan_summary && (
        <div className="card">
          <h3>Implementation plan</h3>
          <pre className="plan-preview">{v.plan_summary}</pre>
        </div>
      )}
    </>
  );
}