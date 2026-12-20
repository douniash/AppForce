"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";

type Project = { id: string; name: string };
type Memory = {
  id: string;
  scope: string;
  scope_id: string | null;
  kind: string;
  body: string;
  created_at: string;
};

export default function KnowledgePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [rows, setRows] = useState<Memory[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (selected: string) => {
    const query = selected ? `/memory?project_id=${selected}` : "/memory";
    setRows(await apiGet<Memory[]>(query));
  }, []);

  useEffect(() => {
    void apiGet<Project[]>("/projects")
      .then((items) => {
        setProjects(items);
        const first = items[0]?.id ?? "";
        setProjectId(first);
        return load(first);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [load]);

  return (
    <>
      <h2>Knowledge Base</h2>
      <p className="muted">
        Agents receive a selection of global, project, agent, and task records. The repository is not sent in full.
      </p>
      {error && <p className="error">{error}</p>}
      <label>
        Project
        <select
          value={projectId}
          onChange={(event) => {
            const next = event.target.value;
            setProjectId(next);
            void load(next).catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
          }}
        >
          <option value="">All records</option>
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
      </label>
      {rows.length === 0 && !error && <p className="muted">No memory records yet.</p>}
      <ul className="notification-list">
        {rows.map((row) => (
          <li key={row.id} className="card">
            <div className="factory-task-row">
              <strong>{row.kind}</strong>
              <span className="chip chip-soft">{row.scope}</span>
            </div>
            <p>{row.body}</p>
            <p className="muted">{new Date(row.created_at).toLocaleString()}</p>
            {row.scope === "project" && row.scope_id && (
              <Link href={`/projects/${row.scope_id}`}>Open project</Link>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
