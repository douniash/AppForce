"use client";

import { useEffect, useState } from "react";
import { Tag } from "@carbon/react";
import { FlowSteps } from "@/components/FlowSteps";
import { apiDelete, apiGet, apiPost } from "@/lib/api";
import { buildProjectSteps, maintenanceProjectSteps } from "@/lib/project-steps.mjs";

type Project = {
  id: string;
  name: string;
  category: string;
  status: string;
};

type Run = {
  status: string;
  tasks: { title: string; status: string; agent_key: string }[];
};

type Ticket = { id: string; title: string; status: string; branch?: string | null };
type MaintenanceDetail = {
  profiles: string[];
  profiles_confirmed: boolean;
  repository: { needs_storage_choice: boolean };
  tickets: Ticket[];
};
type Preview = { url: string | null; status: string; branch: string | null; reachable?: boolean };

export function ProjectOverview({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [maintenance, setMaintenance] = useState<MaintenanceDetail | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const next = await apiGet<Project>(`/projects/${projectId}`);
      if (cancelled) return;
      setProject(next);
      const runs = await apiGet<Run[]>(`/projects/${projectId}/runs`);
      if (cancelled) return;
      const active =
        runs.find((row) => ["pending", "running", "blocked", "paused"].includes(row.status)) ?? runs[0] ?? null;
      setRun(active);
      if (next.category === "maintenance") {
        const detail = await apiGet<MaintenanceDetail>(`/maintenance/${projectId}`);
        const site = await apiGet<Preview>(`/maintenance/${projectId}/preview`).catch(() => null);
        if (!cancelled) {
          setMaintenance(detail);
          setPreview(site);
        }
      } else if (!cancelled) {
        setMaintenance(null);
        setPreview(null);
      }
    };
    void load().catch(() => undefined);
    const timer = window.setInterval(() => void load().catch(() => undefined), 4000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [projectId]);

  const runningTasks = (run?.tasks ?? []).filter((task) => task.status === "running");
  const openTasks = (run?.tasks ?? []).filter((task) => ["ready", "running", "blocked", "pending"].includes(task.status));
  const openTickets = (maintenance?.tickets ?? []).filter((ticket) => ticket.status !== "archived");
  const steps =
    project?.category === "maintenance" ? maintenanceProjectSteps(maintenance) : buildProjectSteps(project?.status ?? "draft");
  const siteReady = Boolean(
    project?.category === "maintenance" &&
      maintenance?.profiles.includes("web-next") &&
      maintenance.profiles_confirmed &&
      !maintenance.repository.needs_storage_choice,
  );
  const siteUp = Boolean(siteReady && preview?.reachable && preview.url);
  const previewBranch =
    maintenance?.tickets.find((ticket) => ticket.branch && (ticket.status === "running" || ticket.status === "blocked"))?.branch ||
    "develop";

  async function stopLiveSite() {
    setPreviewBusy(true);
    try {
      setPreview(await apiDelete<Preview>(`/maintenance/${projectId}/preview`));
    } finally {
      setPreviewBusy(false);
    }
  }

  async function openLiveSite() {
    if (siteUp && preview?.url && preview.branch === previewBranch) {
      window.open(preview.url, "_blank", "noopener,noreferrer");
      return;
    }
    setPreviewBusy(true);
    try {
      const started = await apiPost<Preview>(`/maintenance/${projectId}/preview`, { branch: previewBranch });
      setPreview(started);
      if (started.url) window.open(started.url, "_blank", "noopener,noreferrer");
    } finally {
      setPreviewBusy(false);
    }
  }

  return (
    <section className="project-home">
      <header className="card">
        <p className="muted">Project</p>
        <div className="project-name-row">
          <h2>{project?.name ?? "Project"}</h2>
          <div className="project-live-actions">
            {siteUp && preview?.url ? (
              <a className="project-live-link" href={preview.url} target="_blank" rel="noreferrer">
                <span className="live-light is-up" role="status" aria-label="Live site is running" />
                Live site
              </a>
            ) : siteReady ? (
              <button type="button" disabled={previewBusy} onClick={() => void openLiveSite()}>
                Open live site
              </button>
            ) : null}
            {preview?.status === "running" ? (
              <button type="button" className="secondary" disabled={previewBusy} onClick={() => void stopLiveSite()}>
                Stop
              </button>
            ) : null}
          </div>
        </div>
        <div className="maint-meta">
          <Tag type={project?.status === "running" ? "green" : "blue"} className={project?.status === "running" ? "is-running" : undefined}>
            {project?.status ?? "loading"}
          </Tag>
          {project?.category === "maintenance" ? <Tag type="cyan">Maintenance</Tag> : <Tag type="gray">Build</Tag>}
        </div>
        <FlowSteps label="Project steps" steps={steps} />
      </header>
      <div className="project-glance">
        <section className="card">
          <h3>Status</h3>
          <p className={project?.status === "running" ? "is-running" : undefined}>{project?.status ?? "Loading"}</p>
          <p className={run?.status === "running" ? "is-running" : "muted"}>{run ? `Run ${run.status}` : "No run yet"}</p>
        </section>
        <section className="card">
          <h3>Agent now</h3>
          {runningTasks.length === 0 ? (
            <p>No agent is running.</p>
          ) : (
            runningTasks.map((task) => (
              <p key={`${task.agent_key}-${task.title}`} className="is-running">
                {task.agent_key} is running {task.title}.
              </p>
            ))
          )}
        </section>
        <section className="card">
          <h3>Open work</h3>
          {project?.category === "maintenance" ? (
            openTickets.length === 0 ? (
              <p>No open tickets.</p>
            ) : (
              <ul className="project-open-list">
                {openTickets.map((ticket) => (
                  <li key={ticket.id} className={ticket.status === "running" ? "is-running" : undefined}>
                    {ticket.title} · {ticket.status}
                  </li>
                ))}
              </ul>
            )
          ) : openTasks.length === 0 ? (
            <p>No open tasks.</p>
          ) : (
            <ul className="project-open-list">
              {openTasks.slice(0, 6).map((task) => (
                <li key={`${task.agent_key}-${task.title}`} className={task.status === "running" ? "is-running" : undefined}>
                  {task.title} · {task.status}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}
