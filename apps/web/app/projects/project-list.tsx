"use client";

import Link from "next/link";
import { formatCostDual } from "@/lib/format-cost";
import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Project = {
  id: string;
  name: string;
  category: string;
  status: string;
  budget_eur: number;
  cost_month_eur: number;
  profiles: { profile_key: string; target?: string | null }[];
};

export function ProjectList() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [web, setWeb] = useState(true);
  const [apiProfile, setApiProfile] = useState(true);
  const [mobile, setMobile] = useState(false);
  const [mobileTarget, setMobileTarget] = useState("android");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    try {
      setProjects(await apiGet<Project[]>("/projects"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Load failed");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    const profiles: string[] = [];
    if (web) profiles.push("web-next");
    if (apiProfile) profiles.push("rest-fastapi");
    if (mobile) profiles.push("mobile-maui");
    if (profiles.length === 0) {
      setError("Select at least one profile");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await apiPost("/projects", {
        name,
        category: "new_application",
        profiles,
        mobile_target: mobile ? mobileTarget : null,
        budget_eur: 50,
        autonomy: "semi_autonomous",
      });
      setName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <div className="card">
        <h3>New project</h3>
        <form onSubmit={createProject}>
          <div className="field">
            <label htmlFor="name">Name</label>
            <input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              placeholder="Class booking"
            />
          </div>
          <div className="field">
            <label>
              <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />{" "}
              web-next
            </label>
          </div>
          <div className="field">
            <label>
              <input
                type="checkbox"
                checked={apiProfile}
                onChange={(e) => setApiProfile(e.target.checked)}
              />{" "}
              rest-fastapi
            </label>
          </div>
          <div className="field">
            <label>
              <input type="checkbox" checked={mobile} onChange={(e) => setMobile(e.target.checked)} />{" "}
              mobile-maui
            </label>
          </div>
          {mobile && (
            <div className="field">
              <label htmlFor="mobile-target">Mobile target</label>
              <select
                id="mobile-target"
                value={mobileTarget}
                onChange={(e) => setMobileTarget(e.target.value)}
              >
                <option value="android">android</option>
                <option value="windows">windows</option>
              </select>
            </div>
          )}
          <p className="muted">fabric-powerbi is deferred and cannot be selected.</p>
          <button type="submit" disabled={loading}>
            {loading ? "Creating…" : "Create project"}
          </button>
          {error && <p className="error">{error}</p>}
        </form>
      </div>
      <div className="card">
        <h3>All projects</h3>
        {projects.length === 0 ? (
          <p className="muted">No projects yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th>Budget</th>
                <th>AI cost (month)</th>
                <th>Profiles</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id}>
                  <td>
                    <Link href={`/projects/${p.id}`}>{p.name}</Link>
                  </td>
                  <td>
                    <span className="pill">{p.status}</span>
                  </td>
                  <td>€{p.budget_eur.toFixed(2)}</td>
                  <td>{formatCostDual(p.cost_month_eur ?? 0)}</td>
                  <td>
                    {p.profiles
                      .map((x) => (x.target ? `${x.profile_key}:${x.target}` : x.profile_key))
                      .join(", ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}