"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiDelete, apiGet, apiPost } from "@/lib/api";
import { formatCostDual } from "@/lib/format-cost";
import { FlowSteps } from "@/components/FlowSteps";
import { projectActivity } from "@/lib/project-activity.mjs";
import { factorySteps } from "@/lib/project-steps.mjs";

type Task = {
  id: string;
  key: string;
  title: string;
  agent_key: string;
  status: string;
  last_error: string | null;
  reserved_eur?: number;
  actual_eur?: number;
};

type Timeline = {
  id: string;
  title: string;
  status: string;
  agent_key: string;
  duration_seconds: number | null;
  reserved_eur: number;
  actual_eur: number;
  last_error: string | null;
  tool_calls: {
    id: string;
    tool_name: string;
    request: string | null;
    result: string | null;
    exit_code: number | null;
  }[];
  checkpoints: { id: string; git_sha: string | null; sequence: number }[];
  artifacts: { id: string; type: string; title: string; body: string | null }[];
  usage: {
    model: string;
    input_tokens: number;
    output_tokens: number;
    cost_eur: number;
  }[];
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
  cost_actual_eur?: number;
  cost_reserved_eur?: number;
  budget_eur?: number;
  limit_state?: string;
};

type Project = {
  id: string;
  profiles: { profile_key: string; target?: string | null }[];
};

type Preview = {
  url: string | null;
  port: number;
  status: string;
};

type CiStatus = {
  status: string;
  detail: string;
};

type Scan = {
  critical: number;
  status: string;
  findings: { severity: string; package: string; detail: string }[];
};

type Props = {
  projectId: string;
  onProjectStatus?: (status: string) => void;
};

export function FactoryRun({ projectId, onProjectStatus }: Props) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [profiles, setProfiles] = useState<Project["profiles"]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dockerMessage, setDockerMessage] = useState<string | null>(null);
  const [dockerOk, setDockerOk] = useState(false);
  const [selectedTask, setSelectedTask] = useState<string | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [instruction, setInstruction] = useState("");
  const [priority, setPriority] = useState("10");
  const retriedRun = useRef<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [ci, setCi] = useState<CiStatus | null>(null);
  const [scan, setScan] = useState<Scan | null>(null);

  const load = useCallback(async () => {
    const [runRows, docker, project, previewRow, ciRow, scanRow] = await Promise.all([
      apiGet<Run[]>(`/projects/${projectId}/runs`),
      apiGet<{ available: boolean; message: string }>("/platform/docker-status"),
      apiGet<Project>(`/projects/${projectId}`),
      apiGet<Preview>(`/projects/${projectId}/preview`),
      apiGet<CiStatus>(`/projects/${projectId}/ci`),
      apiGet<Scan>(`/projects/${projectId}/security-scan`),
    ]);
    setRuns(runRows);
    setProfiles(project.profiles);
    setDockerMessage(docker.message);
    setDockerOk(docker.available);
    setPreview(previewRow);
    setCi(ciRow);
    setScan(scanRow);
    window.dispatchEvent(new CustomEvent("inbox-changed"));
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
  const activity = projectActivity(active ?? null);

  const limitLabel =
    active?.limit_state === "exceeded"
      ? "Limit exceeded"
      : active?.limit_state === "approaching"
        ? "Approaching limit"
        : active?.limit_state === "notice"
          ? "50% of budget used"
          : null;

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

  const needsFlutterMigration = profiles.some((profile) => profile.profile_key === "mobile-maui");
  const hasWeb = profiles.some((profile) => profile.profile_key === "web-next");

  async function startPreview() {
    setBusy(true);
    setError(null);
    try {
      setPreview(await apiPost<Preview>(`/projects/${projectId}/preview`, {}));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview failed");
    } finally {
      setBusy(false);
    }
  }

  async function stopPreview() {
    setBusy(true);
    setError(null);
    try {
      setPreview(await apiDelete<Preview>(`/projects/${projectId}/preview`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Stop preview failed");
    } finally {
      setBusy(false);
    }
  }

  async function runScan() {
    setBusy(true);
    setError(null);
    try {
      setScan(await apiPost<Scan>(`/projects/${projectId}/security-scan`, {}));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  async function refreshCi() {
    setBusy(true);
    setError(null);
    try {
      setCi(await apiPost<CiStatus>(`/projects/${projectId}/ci/refresh`, {}));
    } catch (e) {
      setError(e instanceof Error ? e.message : "CI refresh failed");
    } finally {
      setBusy(false);
    }
  }

  async function migrateToFlutter() {
    setBusy(true);
    setError(null);
    try {
      await apiPost<Project>(`/projects/${projectId}/migrate-mobile`, {});
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Migration failed");
    } finally {
      setBusy(false);
    }
  }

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

  async function controlRun(action: "pause" | "resume" | "cancel") {
    if (!active) return;
    setBusy(true);
    setError(null);
    try {
      await apiPost<Run>(`/runs/${active.id}/${action}`, {});
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : `${action} failed`);
    } finally {
      setBusy(false);
    }
  }

  async function openTimeline(taskId: string) {
    setSelectedTask(taskId);
    const row = await apiGet<Timeline>(`/tasks/${taskId}`);
    setTimeline(row);
  }

  async function sendInstruction() {
    if (!selectedTask || !instruction.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const row = await apiPost<Timeline>(`/tasks/${selectedTask}/instructions`, {
        instruction: instruction.trim(),
      });
      setTimeline(row);
      setInstruction("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Instruction failed");
    } finally {
      setBusy(false);
    }
  }

  async function cancelSelectedTask() {
    if (!selectedTask) return;
    setBusy(true);
    setError(null);
    try {
      const row = await apiPost<Timeline>(`/tasks/${selectedTask}/cancel`, {});
      setTimeline(row);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cancel task failed");
    } finally {
      setBusy(false);
    }
  }

  async function restartCheckpoint() {
    if (!selectedTask) return;
    setBusy(true);
    setError(null);
    try {
      const row = await apiPost<Timeline>(`/tasks/${selectedTask}/restart-checkpoint`, {
        reset_retries: true,
      });
      setTimeline(row);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Restart failed");
    } finally {
      setBusy(false);
    }
  }

  async function savePriority() {
    if (!selectedTask) return;
    setBusy(true);
    setError(null);
    try {
      const row = await apiPost<Timeline>(`/tasks/${selectedTask}/priority`, {
        priority: Number(priority),
      });
      setTimeline(row);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Priority failed");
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
            Developer and QA tasks run allowlisted commands in Docker (Node 22, Python 3.12, and Flutter Android).
          </p>
        </div>
        {needsFlutterMigration && (
          <button type="button" onClick={() => void migrateToFlutter()} disabled={busy}>
            {busy ? "Migrating…" : "Migrate to Flutter"}
          </button>
        )}
        {!active && !needsFlutterMigration && (
          <button type="button" onClick={() => void startBuild()} disabled={busy}>
            {busy ? "Starting…" : "Start build"}
          </button>
        )}
        {sandboxBlocked && (
          <button type="button" onClick={() => void retrySandbox()} disabled={busy || !dockerOk}>
            {busy ? "Retrying…" : "Retry sandbox tasks"}
          </button>
        )}
        {active && ["pending", "running", "blocked"].includes(active.status) && (
          <div className="factory-controls">
            <button type="button" className="secondary" onClick={() => void controlRun("pause")} disabled={busy}>
              Pause
            </button>
            <button type="button" className="secondary" onClick={() => void controlRun("cancel")} disabled={busy}>
              Cancel run
            </button>
          </div>
        )}
        {active?.status === "paused" && (
          <div className="factory-controls">
            <button type="button" onClick={() => void controlRun("resume")} disabled={busy}>
              Resume
            </button>
            <button type="button" className="secondary" onClick={() => void controlRun("cancel")} disabled={busy}>
              Cancel run
            </button>
          </div>
        )}
      </header>

      {hasWeb && (
        <div className="factory-preview">
          <p className="muted">
            Preview stays on this computer at 127.0.0.1
            {preview?.url ? (
              <>
                {": "}
                <a href={preview.url} target="_blank" rel="noreferrer">
                  {preview.url}
                </a>
              </>
            ) : (
              ". Start it after the web app builds."
            )}
          </p>
          <div className="factory-controls">
            <button type="button" onClick={() => void startPreview()} disabled={busy || !dockerOk}>
              {busy ? "Working…" : "Start preview"}
            </button>
            {preview?.status === "running" && (
              <button type="button" className="secondary" onClick={() => void stopPreview()} disabled={busy}>
                Stop preview
              </button>
            )}
          </div>
        </div>
      )}

      <div className="factory-preview">
        <p className="muted">
          CI: {ci?.status ?? "pending"}
          {ci?.detail ? ` — ${ci.detail}` : ""}
        </p>
        <p className="muted">
          Security scan: {scan?.status ?? "pending"}
          {scan ? ` · critical findings ${scan.critical}` : ""}
        </p>
        <div className="factory-controls">
          <button type="button" className="secondary" onClick={() => void refreshCi()} disabled={busy}>
            Refresh CI
          </button>
          <button type="button" className="secondary" onClick={() => void runScan()} disabled={busy || !dockerOk}>
            Run security scan
          </button>
        </div>
      </div>

      {dockerMessage && (
        <p className={`factory-docker-hint ${dockerOk ? "ok" : "pending"}`}>
          {dockerMessage}
        </p>
      )}

      {active?.status === "blocked" && (
        <p className="factory-docker-hint pending">
          {active.open_gate === "merge"
            ? "Waiting for your merge approval. "
            : active.open_gate === "architecture"
              ? "Waiting for your architecture approval. "
              : "Waiting for your approval. "}
          <Link href="/approvals">Open Approvals</Link>
          {active.open_gate === "merge"
            ? " to accept or reject the code review."
            : active.open_gate === "architecture"
              ? " to accept or reject the API contract."
              : " to continue a blocked task."}
        </p>
      )}

      {error && <p className="error">{error}</p>}

      {active ? (
        <>
          <div className={`project-activity activity-${activity.state}`}>
            <span className={`activity-dot ${activity.animate ? "is-live" : ""}`} aria-hidden />
            <div>
              <strong>{activity.label}</strong>
              <p>{activity.detail}</p>
            </div>
          </div>
          <div className="factory-run-meta">
            <span className={`chip${active.status === "running" ? " is-running" : ""}`}>{active.status}</span>
            <span className="chip chip-soft">{active.template_key}</span>
            <span className="chip chip-soft">{active.progress_percent}%</span>
            <span className="chip chip-soft">
              Cost {formatCostDual(active.cost_actual_eur ?? 0)} · reserved{" "}
              {formatCostDual(active.cost_reserved_eur ?? 0)}
              {active.budget_eur ? ` · budget ${formatCostDual(active.budget_eur)}` : ""}
            </span>
            {limitLabel && <span className="chip chip-alert">{limitLabel}</span>}
          </div>
          {active.status === "paused" && (
            <p className="factory-docker-hint pending">
              This run is paused. Resume continues ready tasks. If a task paused for budget, raise the
              budget on the Cost panel first.
            </p>
          )}
          <FlowSteps label="Build steps" steps={factorySteps(active)} />
          <ol className="factory-timeline">
            {active.tasks.map((task) => (
              <li
                key={task.id}
                className={`factory-task status-${task.status}${task.status === "running" ? " is-live" : ""}`}
              >
                <button
                  type="button"
                  className="factory-task-row task-open"
                  onClick={() => {
                    void openTimeline(task.id).catch((e) =>
                      setError(e instanceof Error ? e.message : "Timeline failed"),
                    );
                  }}
                >
                  <strong>{task.title}</strong>
                  <span className="chip chip-soft">{task.agent_key}</span>
                  <span className={`pill${task.status === "running" ? " is-running" : ""}`}>{task.status}</span>
                </button>
                {task.last_error && <p className="error factory-task-error">{task.last_error}</p>}
              </li>
            ))}
          </ol>
          {timeline && selectedTask === timeline.id && (
            <section className="task-timeline card">
              <h3>{timeline.title} timeline</h3>
              <p className="muted">
                {timeline.agent_key} · {timeline.status}
                {timeline.duration_seconds != null ? ` · ${timeline.duration_seconds.toFixed(1)}s` : ""}
                {` · cost ${formatCostDual(timeline.actual_eur)} · reserved ${formatCostDual(timeline.reserved_eur)}`}
              </p>
              {timeline.last_error && <p className="error">{timeline.last_error}</p>}
              <h4>Model calls</h4>
              {timeline.usage.length === 0 && <p className="muted">No model usage recorded for this task.</p>}
              {timeline.usage.map((row, index) => (
                <p key={`${row.model}-${index}`}>
                  {row.model}: {row.input_tokens} in / {row.output_tokens} out · {formatCostDual(row.cost_eur)}
                </p>
              ))}
              <h4>Tool calls</h4>
              {timeline.tool_calls.length === 0 && <p className="muted">No tool calls stored for this task.</p>}
              {timeline.tool_calls.map((call) => (
                <details key={call.id}>
                  <summary>
                    {call.tool_name}
                    {call.exit_code != null ? ` · exit ${call.exit_code}` : ""}
                  </summary>
                  {call.request && <pre>{call.request}</pre>}
                  {call.result && <pre>{call.result}</pre>}
                </details>
              ))}
              <h4>Tests and artifacts</h4>
              {timeline.artifacts.length === 0 && <p className="muted">No artifacts for this task.</p>}
              {timeline.artifacts.map((artifact) => (
                <details key={artifact.id}>
                  <summary>
                    {artifact.type}: {artifact.title}
                  </summary>
                  {artifact.body && <pre>{artifact.body}</pre>}
                </details>
              ))}
              <h4>Checkpoints</h4>
              {timeline.checkpoints.length === 0 && <p className="muted">No checkpoint stored for this task.</p>}
              {timeline.checkpoints.map((checkpoint) => (
                <p key={checkpoint.id}>
                  #{checkpoint.sequence} {checkpoint.git_sha ?? "no sha"}
                </p>
              ))}
              {timeline.status !== "passed" && timeline.status !== "cancelled" && (
                <div className="task-controls">
                  <label htmlFor="task-instruction">New instruction</label>
                  <textarea
                    id="task-instruction"
                    rows={3}
                    value={instruction}
                    onChange={(e) => setInstruction(e.target.value)}
                  />
                  <div className="factory-controls">
                    <button type="button" onClick={() => void sendInstruction()} disabled={busy || !instruction.trim()}>
                      Send instruction
                    </button>
                    <button type="button" className="secondary" onClick={() => void restartCheckpoint()} disabled={busy}>
                      Restart from checkpoint
                    </button>
                    <button type="button" className="secondary" onClick={() => void cancelSelectedTask()} disabled={busy}>
                      Cancel task
                    </button>
                  </div>
                  <label htmlFor="task-priority">Priority</label>
                  <div className="factory-controls">
                    <input
                      id="task-priority"
                      type="number"
                      min={0}
                      max={100}
                      value={priority}
                      onChange={(e) => setPriority(e.target.value)}
                    />
                    <button type="button" className="secondary" onClick={() => void savePriority()} disabled={busy}>
                      Set priority
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}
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