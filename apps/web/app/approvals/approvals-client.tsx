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
  project_name: string | null;
  plan_summary: string | null;
};

export function ApprovalsClient() {
  const [rows, setRows] = useState<Approval[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectNotes, setRejectNotes] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    setRows(await apiGet<Approval[]>("/approvals?status=open"));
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
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Decision failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="card">
      <h3>Open approvals</h3>
      {error && <p className="error">{error}</p>}
      {rows.length === 0 ? (
        <p className="muted">No open approvals.</p>
      ) : (
        <ul className="req-list">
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
                  {row.type === "architecture" ? "Approve API contract" : "Approve plan"}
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
    </div>
  );
}