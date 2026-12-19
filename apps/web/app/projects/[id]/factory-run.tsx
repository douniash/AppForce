"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";

type Task = {
  id: string;
  key: string;
  title: string;
  agent_key: string;
  status: string;
  last_error: string | null;
};

type Run = {
  id: string;
  project_id: string;
  template_key: string;
  status: string;
  progress_percent: number;
  tasks: Task[];
  docker_available: boolean;
  open_gate?: string | null;
  pull_request_url?: string | null;
};

type Props = {
  projectId: string;
  onProjectStatus?: (status: string) => void;
};

export function FactoryRun({ projectId, onProjectStatus }: Props) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dockerMessage, setDockerMessage] = useState<string | null>(null);
  const [dockerOk, setDockerOk] = useState(false);
  const retriedRun = useRef<string | null>(null);

  const load = useCallback(async () => {
    const [runRows, docker] = await Promise.all([
      apiGet<Run[]>(`/projects/${projectId}/runs`),
      apiGet<{ available: boolean; message: string }>("/platform/docker-status"),
    ]);
    setRuns(runRows);
    setDockerMessage(docker.message);
    setDockerOk(docker.available);
  }, [projectId]);

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
    const timer = window.setInterval(() => {
      void load().catch(() => undefined);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [load]);

  const active =
    runs.find((r) => ["pending", "running", "blocked", "paused"].includes(r.status)) ?? runs[0];

  const sandboxBlocked =
    active?.tasks.some(
      (task) => task.status === "blocked" && (task.last_error ?? "").includes("sandbox_unavailable"),
    ) ?? false;

  async function retrySandbox() {
    if (!active) return;
    setBusy(true);
    setError(null);
    try {
      await apiPost<Run>(`/runs/${active.id}/retry-blocked`, {});
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Retry failed");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!active || !sandboxBlocked || !active.docker_available) return;
    if (retriedRun.current === active.id) return;
    retriedRun.current = active.id;
    void retrySandbox();
  }, [active, sandboxBlocked]);

  async function startBuild() {
    setBusy(true);
    setError(null);
    try {
      await apiPost<Run>(`/projects/${projectId}/runs`, {});
      onProjectStatus?.("building");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Start failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card elevated factory-panel">
      <header className="factory-head">
        <div>
          <p className="studio-eyebrow">P3 Factory</p>
          <h2 className="section-title">Build run</h2>
          <p className="muted factory-sub">
            Developer and QA tasks run allowlisted commands in Docker (Node 22 and Python 3.12).
          </p>
        </div>
        {!active && (
          <button type="button" onClick={() => void startBuild()} disabled={busy}>
            {busy ? "Starting…" : "Start build"}
          </button>
        )}
        {sandboxBlocked && (
          <button type="button" onClick={() => void retrySandbox()} disabled={busy || !dockerOk}>
            {busy ? "Retrying…" : "Retry sandbox tasks"}
          </button>
        )}
      </header>

      {dockerMessage && (
        <p className={`factory-docker-hint ${dockerOk ? "ok" : "pending"}`}>
          {dockerMessage}
        </p>
      )}

      {active?.status === "blocked" && (
        <p className="factory-docker-hint pending">
          {active.open_gate === "merge"
            ? "Waiting for your merge approval. "
            : "Waiting for your architecture approval. "}
          <Link href="/approvals">Open Approvals</Link>
          {active.open_gate === "merge"
            ? " to accept or reject the code review."
            : " to accept or reject the API contract."}
        </p>
      )}

      {error && <p className="error">{error}</p>}

      {active ? (
        <>
          <div className="factory-run-meta">
            <span className="chip">{active.status}</span>
            <span className="chip chip-soft">{active.template_key}</span>
            <span className="chip chip-soft">{active.progress_percent}%</span>
          </div>
          <ol className="factory-timeline">
            {active.tasks.map((task) => (
              <li key={task.id} className={`factory-task status-${task.status}`}>
                <div className="factory-task-row">
                  <strong>{task.title}</strong>
                  <span className="chip chip-soft">{task.agent_key}</span>
                  <span className="pill">{task.status}</span>
                </div>
                {task.last_error && <p className="error factory-task-error">{task.last_error}</p>}
              </li>
            ))}
          </ol>
          {active.pull_request_url && (
            <p className="factory-docker-hint ok">
              Pull request into develop:{" "}
              <a href={active.pull_request_url} target="_blank" rel="noreferrer">
                {active.pull_request_url}
              </a>
            </p>
          )}
          <p className="muted factory-worker-hint">
            <Link href="/events">Open the event viewer</Link> for errors, the job queue, and agent
            activity. The worker is <code>services\api\run-worker.bat</code>.
          </p>
        </>
      ) : (
        <p className="muted">
          No factory run yet. Start a build to enqueue tasks from the approved plan (template{" "}
          <code>new_web_api</code>).
        </p>
      )}
    </section>
  );
}