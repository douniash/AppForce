"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { CostPanel } from "./cost-panel";
import { FactoryRun } from "./factory-run";
import { RepositoryPanel } from "./repository-panel";
import { MaintenanceSwitch } from "./maintenance-switch";
import { RequirementsStudio } from "./requirements-studio";

type Project = { id: string; status: string };

export function ProjectWorkspace({ projectId }: { projectId: string }) {
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    void apiGet<Project>(`/projects/${projectId}`)
      .then((p) => setStatus(p.status))
      .catch(() => setStatus(null));
  }, [projectId]);

  const showFactory = status === "planned" || status === "building";

  return (
    <div className="project-workspace">
      <RequirementsStudio projectId={projectId}>
        <RepositoryPanel projectId={projectId} />
        <MaintenanceSwitch projectId={projectId} />
        {showFactory && (
          <FactoryRun projectId={projectId} onProjectStatus={(s) => setStatus(s)} />
        )}
        <CostPanel projectId={projectId} />
      </RequirementsStudio>
    </div>
  );
}