import { apiGet } from "@/lib/api";

type Agent = {
  key: string;
  role: string;
  model_class: string;
  status: string;
  max_cost_eur_per_task: number;
  max_runtime_minutes: number;
  prompt_version: number | null;
};

export default async function AgentsPage() {
  let agents: Agent[] = [];
  let error: string | null = null;
  try {
    agents = await apiGet<Agent[]>("/agents");
  } catch (e) {
    error = e instanceof Error ? e.message : "API error";
  }

  return (
    <>
      <h2>Agent Registry</h2>
      {error && <p className="error">{error}</p>}
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Key</th>
              <th>Role</th>
              <th>Model class</th>
              <th>Limits</th>
              <th>Prompt v</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {agents.map((a) => (
              <tr key={a.key}>
                <td>{a.key}</td>
                <td>{a.role}</td>
                <td>{a.model_class}</td>
                <td>
                  €{a.max_cost_eur_per_task} / {a.max_runtime_minutes}m
                </td>
                <td>{a.prompt_version ?? "—"}</td>
                <td>
                  <span className={a.status === "active" ? "pill ok" : "pill bad"}>{a.status}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}