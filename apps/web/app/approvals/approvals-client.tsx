"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";

type Approval = {
  id: string;
  project_id: string;
  requirement_version_id: string | null;
  type: string;
  status: string;
  notes: string | null;
  created_at: string;
  decided_at: string | null;
  project_name: string | null;
  plan_summary: string | null;
};

function formatWhen(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ApprovalsClient() {
  const [rows, setRows] = useState<Approval[]>([]);
  const [history, setHistory] = useState<Approval[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectNotes, setRejectNotes] = useState<Record<string, string>>({});
  const [tab, setTab] = useState<"open" | "history">("open");

  const load = useCallback(async () => {
    const [openRows, decidedRows] = await Promise.all([
      apiGet<Approval[]>("/approvals?status=open"),
      apiGet<Approval[]>("/approvals?status=decided"),
    ]);
    setRows(openRows);
    setHistory(decidedRows);
    setError(null);
  }, []);

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [load]);

  async function decide(id: string, decision: "approved" | "rejected") {
    setBusyId(id);
    setError(null);
    try {
      await apiPost(`/approvals/${id}/decide`, {
        decision,
        notes: rejectNotes[id] || null,
      });
      window.dispatchEvent(new CustomEvent("inbox-changed"));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Decision failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="card">
      <div className="studio-tabs" role="tablist" aria-label="Approval views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "open"}
          className={tab === "open" ? "studio-tab active" : "studio-tab"}
          onClick={() => setTab("open")}
        >
          Open
          <span className={`tab-count${rows.length === 0 ? " muted-count" : ""}`}>{rows.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "history"}
          className={tab === "history" ? "studio-tab active" : "studio-tab"}
          onClick={() => setTab("history")}
        >
          History
          <span className="tab-count muted-count">{history.length}</span>
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {tab === "open" && rows.length === 0 ? (
        <p className="muted approval-tab-panel">No open approvals.</p>
      ) : null}
      {tab === "open" && rows.length > 0 && (
        <ul className="req-list approval-tab-panel">
          {rows.map((row) => (
            <li key={row.id} style={{ marginBottom: "1.5rem" }}>
              <strong>{row.project_name ?? row.project_id}</strong>{" "}
              <span className="pill">{row.type}</span>
              <p>
                <Link href={`/projects/${row.project_id}`}>Open project</Link>
              </p>
              {row.plan_summary ? (
                <>
                  <p className="muted approval-plan-hint">
                    {row.type === "architecture"
                      ? "API contract and ADR from the architect. Approve to start implementation."
                      : row.type === "merge"
                        ? "Code review from the reviewer. Approve merge to close the factory run. Reject sends the review back."
                        : row.type === "stagnation"
                          ? "The same test or build error repeated three times. Approve to retry the blocked task."
                          : "Full plan — scroll to see Product Owner decisions at the top."}
                  </p>
                  <pre className="plan-preview plan-preview-tall">{row.plan_summary}</pre>
                </>
              ) : (
                <p className="muted">No plan text on file.</p>
              )}
              <div className="field">
                <label htmlFor={`notes-${row.id}`}>Notes (optional, for reject)</label>
                <textarea
                  id={`notes-${row.id}`}
                  rows={2}
                  value={rejectNotes[row.id] ?? ""}
                  onChange={(e) =>
                    setRejectNotes((prev) => ({ ...prev, [row.id]: e.target.value }))
                  }
                />
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button
                  type="button"
                  disabled={busyId === row.id}
                  onClick={() => void decide(row.id, "approved")}
                >
                  {row.type === "architecture"
                    ? "Approve API contract"
                    : row.type === "merge"
                      ? "Approve merge"
                      : row.type === "stagnation"
                        ? "Retry blocked task"
                        : "Approve plan"}
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busyId === row.id}
                  onClick={() => void decide(row.id, "rejected")}
                >
                  Reject
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {tab === "history" && history.length === 0 ? (
        <p className="muted approval-tab-panel">No approve or reject decisions yet.</p>
      ) : null}
      {tab === "history" && history.length > 0 && (
        <ul className="req-list approval-tab-panel">
          {history.map((row) => (
            <li key={row.id}>
              <div className="events-row-main">
                <strong>{row.project_name ?? row.project_id}</strong>
                <span className="pill">{row.type}</span>
                <span className={`pill ${row.status === "approved" ? "ok" : "bad"}`}>{row.status}</span>
                {row.decided_at && <span className="muted">{formatWhen(row.decided_at)}</span>}
              </div>
              <p>
                <Link href={`/projects/${row.project_id}`}>Open project</Link>
              </p>
              {row.notes && <p className="muted">Notes: {row.notes}</p>}
              {row.plan_summary && (
                <details className="approval-history-body">
                  <summary>
                    {row.type === "architecture"
                      ? "API contract and ADR"
                      : row.type === "merge"
                        ? "Code review"
                        : row.type === "stagnation"
                          ? "Stagnation"
                          : "Plan"}
                  </summary>
                  <pre className="plan-preview">{row.plan_summary}</pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}