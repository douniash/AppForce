"use client";

import Link from "next/link";
import { formatCostDual } from "@/lib/format-cost";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { apiGet, apiPost } from "@/lib/api";
import { confirmDeleteProject, deleteProjectById } from "./delete-project";
import { filterProjects } from "@/lib/filter-projects.mjs";
import {
  formatProjectDate,
  matchesProjectTab,
  matchesProjectType,
  projectType,
} from "@/lib/project-cards.mjs";
import { cardActivity } from "@/lib/project-activity.mjs";

type Project = {
  id: string;
  name: string;
  category: string;
  status: string;
  budget_eur: number;
  cost_month_eur: number;
  progress_percent: number;
  agent_count: number;
  running_agents: number;
  latest_run_status: string | null;
  active_task_title: string | null;
  updated_at: string;
  profiles: { profile_key: string; target?: string | null }[];
};

const TABS = [
  { id: "all", label: "All projects" },
  { id: "progress", label: "In progress" },
  { id: "completed", label: "Completed" },
  { id: "archived", label: "Archived" },
] as const;

export function ProjectList() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [web, setWeb] = useState(true);
  const [apiProfile, setApiProfile] = useState(true);
  const [mobile, setMobile] = useState(false);
  const [category, setCategory] = useState("new_application");
  const [existingRepo, setExistingRepo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [view, setView] = useState<"grid" | "list">("grid");
  const [localQuery, setLocalQuery] = useState("");
  const searchParams = useSearchParams();
  const query = localQuery || searchParams.get("q") || "";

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
    const timer = window.setInterval(() => {
      void load();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [load]);

  const statuses = useMemo(
    () => [...new Set(projects.map((project) => project.status))].sort(),
    [projects],
  );

  const visibleProjects = useMemo(() => {
    const named = filterProjects(projects, query) as Project[];
    return named.filter(
      (project) =>
        matchesProjectTab(project.status, tab) &&
        (statusFilter === "all" || project.status === statusFilter) &&
        matchesProjectType(project.profiles, typeFilter),
    );
  }, [projects, query, tab, statusFilter, typeFilter]);

  async function deleteProject(project: Project) {
    if (!confirmDeleteProject(project.name)) return;
    setDeletingId(project.id);
    setError(null);
    try {
      const result = await deleteProjectById(project.id);
      await load();
      if (result.detail) setError(result.detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setDeletingId(null);
    }
  }

  async function createProject(e: FormEvent) {
    e.preventDefault();
    const profiles: string[] = [];
    if (web) profiles.push("web-next");
    if (apiProfile) profiles.push("rest-fastapi");
    if (mobile) profiles.push("mobile-flutter");
    if (profiles.length === 0) {
      setError("Select at least one profile");
      return;
    }
    if (category !== "new_application" && !existingRepo.trim()) {
      setError("Enter the existing GitHub repository");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await apiPost("/projects", {
        name,
        category,
        profiles,
        mobile_target: mobile ? "android" : null,
        budget_eur: 50,
        autonomy: "semi_autonomous",
        existing_repo: category === "new_application" ? null : existingRepo.trim(),
      });
      setName("");
      setExistingRepo("");
      setCategory("new_application");
      setCreating(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="projects-page">
      <header className="projects-head">
        <div>
          <h2>Projects</h2>
          <p className="muted">Create, organize and monitor your applications.</p>
        </div>
        <button type="button" onClick={() => setCreating((open) => !open)}>
          + New project
        </button>
      </header>

      {creating && (
        <div className="card projects-create">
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
              <label htmlFor="category">Category</label>
              <select id="category" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="new_application">New application</option>
                <option value="maintenance">Maintenance</option>
                <option value="enhancement">Enhancement</option>
                <option value="migration">Migration</option>
                <option value="assessment">Assessment</option>
                <option value="security_optimization">Security optimization</option>
              </select>
            </div>
            {category !== "new_application" && (
              <div className="field">
                <label htmlFor="existing-repo">Existing repository</label>
                <input
                  id="existing-repo"
                  value={existingRepo}
                  onChange={(e) => setExistingRepo(e.target.value)}
                  required
                  placeholder="owner/name"
                />
              </div>
            )}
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
                mobile-flutter
              </label>
            </div>
            {mobile && <p className="muted">Mobile target: android</p>}
            <p className="muted">fabric-powerbi and mobile-maui are deferred and cannot be selected.</p>
            <button type="submit" disabled={loading}>
              {loading ? "Creating…" : "Create project"}
            </button>
            {error && <p className="error">{error}</p>}
          </form>
        </div>
      )}

      <div className="projects-toolbar">
        <input
          value={localQuery}
          onChange={(event) => setLocalQuery(event.target.value)}
          placeholder="Search projects..."
          aria-label="Search projects on this page"
        />
        <select
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          aria-label="All statuses"
        >
          <option value="all">All statuses</option>
          {statuses.map((status) => (
            <option key={status} value={status}>
              {status}
            </option>
          ))}
        </select>
        <select
          value={typeFilter}
          onChange={(event) => setTypeFilter(event.target.value)}
          aria-label="All types"
        >
          <option value="all">All types</option>
          <option value="Web application">Web application</option>
          <option value="Mobile app">Mobile app</option>
          <option value="API">API</option>
        </select>
        <div className="projects-view-toggle" role="group" aria-label="Project view">
          <button
            type="button"
            className={view === "grid" ? "active" : undefined}
            onClick={() => setView("grid")}
            aria-pressed={view === "grid"}
          >
            Grid
          </button>
          <button
            type="button"
            className={view === "list" ? "active" : undefined}
            onClick={() => setView("list")}
            aria-pressed={view === "list"}
          >
            List
          </button>
        </div>
      </div>

      <div className="projects-tabs" role="tablist">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={tab === item.id ? "active" : undefined}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error && !creating && <p className="error">{error}</p>}
      {query ? <p className="muted">Showing projects matching “{query}”.</p> : null}

      {projects.length === 0 ? (
        <p className="muted">No projects yet.</p>
      ) : visibleProjects.length === 0 ? (
        <p className="muted">No projects match this search.</p>
      ) : view === "grid" ? (
        <div className="project-card-grid">
          {visibleProjects.map((project) => {
            const activity = cardActivity(project);
            return (
            <article key={project.id} className="project-card">
              <Link href={`/projects/${project.id}`} className="project-card-link">
                <div className="project-card-top">
                  <span className="project-card-icon" aria-hidden>
                    {projectType(project.profiles) === "Mobile app" ? "▣" : "▢"}
                  </span>
                  <div>
                    <strong>{project.name}</strong>
                    <p className="muted">{projectType(project.profiles)}</p>
                    {project.category === "maintenance" && (
                      <span className="project-maintenance">Maintenance</span>
                    )}
                  </div>
                  <span className={`project-status status-${project.status}`}>{project.status}</span>
                </div>
                <p className={`project-card-activity activity-${activity.state}`}>
                  <span className={`activity-dot ${activity.animate ? "is-live" : ""}`} aria-hidden />
                  <span>
                    {activity.label}
                    {activity.state !== "idle" ? ` · ${activity.detail}` : ""}
                  </span>
                </p>
                <p className="project-card-copy muted">
                  {project.profiles
                    .map((profile) =>
                      profile.target ? `${profile.profile_key}:${profile.target}` : profile.profile_key,
                    )
                    .join(", ")}
                  {" · "}
                  Budget €{project.budget_eur.toFixed(2)}
                  {" · "}
                  AI cost {formatCostDual(project.cost_month_eur ?? 0)}
                </p>
                <div className="project-card-progress">
                  <div className="project-progress-track">
                    <span style={{ width: `${Math.max(0, Math.min(100, project.progress_percent ?? 0))}%` }} />
                  </div>
                  <span>{Math.round(project.progress_percent ?? 0)}%</span>
                </div>
                <div className="project-card-meta muted">
                  <span>Last updated: {formatProjectDate(project.updated_at)}</span>
                  <span>
                    {project.agent_count ?? 0} agent{(project.agent_count ?? 0) === 1 ? "" : "s"}
                  </span>
                </div>
              </Link>
              <button
                type="button"
                className="project-delete"
                disabled={deletingId === project.id}
                onClick={() => void deleteProject(project)}
              >
                {deletingId === project.id ? "Deleting…" : "Delete"}
              </button>
            </article>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Progress</th>
                <th>Budget</th>
                <th>AI cost (month)</th>
                <th>Profiles</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visibleProjects.map((project) => (
                <tr key={project.id}>
                  <td>
                    <Link href={`/projects/${project.id}`}>{project.name}</Link>
                  </td>
                  <td>
                    {project.category === "maintenance" ? (
                      <span className="project-maintenance">Maintenance</span>
                    ) : (
                      <span className="muted">Build</span>
                    )}
                  </td>
                  <td>
                    <span className={`pill${project.status === "running" ? " is-running" : ""}`}>{project.status}</span>
                  </td>
                  <td>{Math.round(project.progress_percent ?? 0)}%</td>
                  <td>€{project.budget_eur.toFixed(2)}</td>
                  <td>{formatCostDual(project.cost_month_eur ?? 0)}</td>
                  <td>
                    {project.profiles
                      .map((profile) =>
                        profile.target ? `${profile.profile_key}:${profile.target}` : profile.profile_key,
                      )
                      .join(", ")}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="project-delete"
                      disabled={deletingId === project.id}
                      onClick={() => void deleteProject(project)}
                    >
                      {deletingId === project.id ? "Deleting…" : "Delete"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
