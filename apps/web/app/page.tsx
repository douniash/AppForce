import Link from "next/link";
import { apiGet } from "@/lib/api-server";
import { formatCostDual } from "@/lib/format-cost";

type Project = {
  id: string;
  name: string;
  category: string;
  status: string;
  progress_percent: number;
  running_agents: number;
  open_approvals: number;
  pending_involvement: number;
  cost_month_eur: number;
  cost_actual_eur: number;
};

type PlatformStatus = {
  docker_ok: boolean;
  github_ok: boolean;
  database: string;
};

type Inbox = {
  pending_answers_total: number;
  open_approvals_total: number;
  projects: {
    project_id: string;
    name: string;
    status: string;
    pending_answers: number;
    open_approvals: number;
  }[];
};

type DailySummary = {
  date: string;
  count: number;
  unread: number;
};

export default async function DashboardPage() {
  let projects: Project[] = [];
  let status: PlatformStatus | null = null;
  let inbox: Inbox | null = null;
  let summary: DailySummary | null = null;
  let error: string | null = null;

  try {
    [projects, status, inbox, summary] = await Promise.all([
      apiGet<Project[]>("/projects"),
      apiGet<PlatformStatus>("/platform/status"),
      apiGet<Inbox>("/platform/inbox"),
      apiGet<DailySummary>("/notifications/summary"),
    ]);
  } catch (e) {
    error = e instanceof Error ? e.message : "API unavailable";
  }

  const active = projects.filter((p) => !["archived", "completed"].includes(p.status)).length;
  const runningAgents = projects.reduce((n, p) => n + p.running_agents, 0);
  const approvals =
    inbox?.open_approvals_total ?? projects.reduce((n, p) => n + p.open_approvals, 0);
  const pendingAnswers =
    inbox?.pending_answers_total ?? projects.reduce((n, p) => n + p.pending_involvement, 0);
  const cost = projects.reduce((n, p) => n + p.cost_month_eur, 0);
  const hasAlerts = pendingAnswers > 0 || approvals > 0;

  return (
    <>
      <h2>Development Control Room</h2>
      {error && (
        <p className="error">Cannot reach API: {error}. Start run-api.bat (port 8001).</p>
      )}
      {summary && (
        <section className="card notification-today">
          <p className="studio-eyebrow">Daily summary</p>
          <h3>Today</h3>
          <p>
            {summary.count} notices, {summary.unread} unread on {summary.date}.{" "}
            <Link href="/notifications">Open notifications</Link>
          </p>
        </section>
      )}

      {inbox && hasAlerts && (
        <div className="alert-banner" role="alert">
          <strong>Action needed</strong>
          <ul className="alert-list">
            {pendingAnswers > 0 && (
              <li>
                <span className="pill pill-warn">{pendingAnswers}</span> requirement answer
                {pendingAnswers === 1 ? "" : "s"} waiting for you —{" "}
                {inbox.projects
                  .filter((p) => p.pending_answers > 0)
                  .map((p, i) => (
                    <span key={p.project_id}>
                      {i > 0 ? ", " : null}
                      <Link href={`/projects/${p.project_id}`}>{p.name}</Link>
                    </span>
                  ))}
              </li>
            )}
            {approvals > 0 && (
              <li>
                <span className="pill pill-warn">{approvals}</span> plan approval
                {approvals === 1 ? "" : "s"} pending — <Link href="/approvals">Review approvals</Link>
              </li>
            )}
          </ul>
        </div>
      )}

      <div className="grid">
        <div className="card stat">
          <div className="label">Active projects</div>
          <div className="value">{active}</div>
        </div>
        <div className={`card stat${runningAgents > 0 ? " is-running" : ""}`}>
          <div className="label">Running agents</div>
          <div className="value">{runningAgents}</div>
        </div>
        <div className={`card stat${pendingAnswers > 0 ? " stat-alert" : ""}`}>
          <div className="label">Needs your answers</div>
          <div className="value">{pendingAnswers}</div>
        </div>
        <div className={`card stat${approvals > 0 ? " stat-alert" : ""}`}>
          <div className="label">Pending approvals</div>
          <div className="value">{approvals}</div>
        </div>
        <div className={`card stat${cost >= 100 ? " stat-alert" : ""}`}>
          <div className="label">AI cost (month)</div>
          <div className="value">{formatCostDual(cost)}</div>
          {cost >= 100 && <p className="muted">Platform warning: monthly AI cost reached €100.</p>}
        </div>
      </div>
      {status && (
        <div className="card muted">
          <p>
            Database: <strong>{status.database}</strong> · Docker:{" "}
            <span className={status.docker_ok ? "ok" : "error"}>
              {status.docker_ok ? "OK" : "Not ready"}
            </span>{" "}
            · GitHub:{" "}
            <span className={status.github_ok ? "ok" : "error"}>
              {status.github_ok ? "OK" : "Not ready"}
            </span>
          </p>
        </div>
      )}
      <div className="card">
        <h3>Projects</h3>
        {projects.length === 0 ? (
          <p className="muted">No projects yet. Create one under Projects.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Project</th>
                <th>Progress</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Your inbox</th>
                <th>Cost</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => {
                const flags: string[] = [];
                if (p.pending_involvement > 0) {
                  flags.push(`${p.pending_involvement} to answer`);
                }
                if (p.open_approvals > 0) {
                  flags.push(`${p.open_approvals} approval`);
                }
                return (
                  <tr key={p.id} className={flags.length ? "row-attention" : undefined}>
                    <td>
                      <Link href={`/projects/${p.id}`}>{p.name}</Link>
                    </td>
                    <td>{p.progress_percent}%</td>
                    <td>
                      {p.category === "maintenance" ? (
                        <span className="project-maintenance">Maintenance</span>
                      ) : (
                        <span className="muted">Build</span>
                      )}
                    </td>
                    <td>
                      <span className={p.status === "running" ? "is-running" : undefined}>{p.status}</span>
                    </td>
                    <td>
                      {flags.length === 0 ? (
                        <span className="muted">—</span>
                      ) : (
                        <span className="pill pill-warn">{flags.join(" · ")}</span>
                      )}
                    </td>
                    <td>{formatCostDual(p.cost_month_eur)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}