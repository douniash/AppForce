"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { projectActivity } from "@/lib/project-activity.mjs";

type Run = {
  status: string;
  open_gate?: string | null;
  tasks: { title: string; status: string }[];
};

export function ProjectActivity({ projectId }: { projectId: string }) {
  const [run, setRun] = useState<Run | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = () => {
      void apiGet<Run[]>(`/projects/${projectId}/runs`)
        .then((rows) => {
          if (cancelled) return;
          const active =
            rows.find((row) => ["pending", "running", "blocked", "paused"].includes(row.status)) ??
            rows[0] ??
            null;
          setRun(active);
        })
        .catch(() => {
          if (!cancelled) setRun(null);
        });
    };
    load();
    const timer = window.setInterval(load, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [projectId]);

  const activity = projectActivity(run);

  return (
    <div
      className={`project-activity activity-${activity.state}`}
      role="status"
      aria-live="polite"
    >
      <span className={`activity-dot ${activity.animate ? "is-live" : ""}`} aria-hidden />
      <div>
        <strong>{activity.label}</strong>
        <p>{activity.detail}</p>
      </div>
    </div>
  );
}
