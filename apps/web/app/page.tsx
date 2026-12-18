import { apiGet } from "@/lib/api";

type Project = {
  id: string;
  name: string;
  status: string;
  progress_percent: number;
  running_agents: number;
  open_approvals: number;
  cost_month_eur: number;
};

type PlatformStatus = {
  docker_ok: boolean;
  github_ok: boolean;
  database: string;
};

export default async function DashboardPage() {
  let projects: Project[] = [];
  let status: PlatformStatus | null = null;
  let error: string | null = null;

  try {
    [projects, status] = await Promise.all([
      apiGet<Project[]>("/projects"),
      apiGet<PlatformStatus>("/platform/status"),
    ]);
  } catch (e) {
    error = e instanceof Error ? e.message : "API unavailable";
  }

  const active = projects.filter((p) => !["archived", "completed"].includes(p.status)).length;
  const runningAgents = projects.reduce((n, p) => n + p.running_agents, 0);
  const approvals = projects.reduce((n, p) => n + p.open_approvals, 0);
  const cost = projects.reduce((n, p) => n + p.cost_month_eur, 0);

  return (
    <>
      <h2>Development Control Room</h2>
      {error && <p className="error">Cannot reach API: {error}. Start uvicorn on port 8000.</p>}
      <div className="grid">
        <div className="card stat">
          <div className="label">Active projects</div>
          <div className="value">{active}</div>
        </div>
        <div className="card stat">
          <div className="label">Running agents</div>
          <div className="value">{runningAgents}</div>
        </div>
        <div className="card stat">
          <div className="label">Pending approvals</div>
          <div className="value">{approvals}</div>
        </div>
        <div className="card stat">
          <div className="label">AI cost (month)</div>
          <div className="value">€{cost.toFixed(2)}</div>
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
                <th>Status</th>
                <th>Cost</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td>{p.progress_percent}%</td>
                  <td>{p.status}</td>
                  <td>€{p.cost_month_eur.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}