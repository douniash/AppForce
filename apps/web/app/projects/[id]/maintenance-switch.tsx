"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Project = { category: string };

export function MaintenanceSwitch({ projectId }: { projectId: string }) {
  const [category, setCategory] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void apiGet<Project>(`/projects/${projectId}`)
      .then((project) => setCategory(project.category))
      .catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load project"));
  }, [projectId]);

  async function convert() {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/projects/${projectId}/maintenance`, {});
      setCategory("maintenance");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not switch to maintenance");
    } finally {
      setBusy(false);
    }
  }

  const inMaintenance = category === "maintenance";

  return (
    <section className="card">
      <h3>Maintenance</h3>
      {inMaintenance ? (
        <>
          <p>
            <span className="project-maintenance">Maintenance</span>
          </p>
          <p className="muted">This project is in maintenance. Open tickets and source control from the maintenance page.</p>
          <Link href={`/maintenance/${projectId}`}>Open maintenance</Link>
        </>
      ) : (
        <>
          <p className="muted">Switch this project to maintenance even if it is not complete. An active factory run must finish or be cancelled first.</p>
          <button type="button" disabled={busy || category === null} onClick={() => void convert()}>
            Switch to maintenance
          </button>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
