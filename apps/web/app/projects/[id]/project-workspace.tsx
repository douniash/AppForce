"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { CostPanel } from "./cost-panel";
import { FactoryRun } from "./factory-run";
import { MaintenancePanel } from "./maintenance-panel";
import { MaintenanceSwitch } from "./maintenance-switch";
import { ProjectOverview } from "./project-overview";
import { RepositoryPanel } from "./repository-panel";
import { RequirementsStudio } from "./requirements-studio";

type Project = { id: string; status: string; category: string };
type Tab = "overview" | "requirements" | "build" | "maintenance" | "repository" | "cost";

export function ProjectWorkspace({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [tab, setTab] = useState<Tab>("overview");

  useEffect(() => {
    void apiGet<Project>(`/projects/${projectId}`)
      .then(setProject)
      .catch(() => setProject(null));
  }, [projectId, tab]);

  const maintenance = project?.category === "maintenance";
  const showFactory = project?.status === "planned" || project?.status === "building" || project?.status === "running";

  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: "Overview" },
    ...(maintenance ? [] : [{ id: "requirements" as const, label: "Requirements" }]),
    ...(maintenance ? [{ id: "maintenance" as const, label: "Maintenance" }] : []),
    ...(!maintenance && showFactory ? [{ id: "build" as const, label: "Build" }] : []),
    { id: "repository", label: "Repository" },
    { id: "cost", label: "Cost" },
  ];

  return (
    <div className="project-workspace project-home">
      <ProjectOverview projectId={projectId} />
      <div className="project-body">
        <div className="project-tabs" role="tablist" aria-label="Project sections" aria-orientation="vertical">
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="project-panel">
          {tab === "overview" && (
            <section className="card">
              <h3>Where to work</h3>
              <p className="muted">
                {maintenance
                  ? "Open Maintenance for tickets, the live site, and source control."
                  : "Open Requirements to answer the Analyst. Build appears after the plan is approved."}
              </p>
              {!maintenance && <MaintenanceSwitch projectId={projectId} onChanged={() => setTab("maintenance")} />}
            </section>
          )}
          {tab === "requirements" && !maintenance && <RequirementsStudio projectId={projectId} embedded />}
          {tab === "build" && !maintenance && showFactory && (
            <FactoryRun projectId={projectId} onProjectStatus={(status) => setProject((current) => (current ? { ...current, status } : current))} />
          )}
          {tab === "maintenance" && maintenance && <MaintenancePanel projectId={projectId} />}
          {tab === "repository" && <RepositoryPanel projectId={projectId} maintenance={maintenance} />}
          {tab === "cost" && <CostPanel projectId={projectId} />}
        </div>
      </div>
    </div>
  );
}
