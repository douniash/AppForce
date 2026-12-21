"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Dialog } from "@/components/Dialog";
import { apiGet, apiPost, apiUpload } from "@/lib/api";

type Ticket = { id: string; project_id: string; title: string; status: string; kind: string };
type Project = { id: string; name: string; profiles_confirmed: boolean; profiles: string[] };
type Board = { projects: Project[]; draft: Ticket[]; running: Ticket[]; waiting: Ticket[] };

export default function MaintenancePage() {
  const [board, setBoard] = useState<Board | null>(null);
  const [githubName, setGithubName] = useState("");
  const [zipName, setZipName] = useState("");
  const [repo, setRepo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [intake, setIntake] = useState<"github" | "zip">("github");

  const load = useCallback(async () => {
    setBoard(await apiGet<Board>("/maintenance"));
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load maintenance"));
  }, [load]);

  async function addGithub(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const project = await apiPost<{ id: string }>("/maintenance/github", { name: githubName, repo });
      window.location.assign(`/projects/${project.id}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not connect repository");
    } finally {
      setBusy(false);
    }
  }

  async function addZip(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("zip") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const project = await apiUpload<{ id: string }>(
        `/maintenance/upload?name=${encodeURIComponent(zipName || file.name)}`,
        file,
        "application/zip",
      );
      window.location.assign(`/projects/${project.id}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not upload ZIP");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="maint-page">
      <header className="maint-head">
        <div>
          <h2>Maintenance</h2>
          <p className="muted">Open a project to work on tickets. Add an existing application when you need a new one.</p>
        </div>
        <button type="button" onClick={() => setAddOpen(true)}>
          Add project
        </button>
      </header>
      {error && !addOpen && <p className="error">{error}</p>}

      {board && (
        <>
          <div className="maint-columns">
            <TicketColumn title="Draft" rows={board.draft} />
            <TicketColumn title="Running" rows={board.running} />
            <TicketColumn title="Waiting or blocked" rows={board.waiting} />
          </div>
          <section className="card">
            <h3>Maintenance projects</h3>
            {board.projects.length === 0 && <p className="muted">No maintenance projects yet. Add one from GitHub or a ZIP.</p>}
            <div className="maint-project-grid">
              {board.projects.map((project) => (
                <Link key={project.id} href={`/projects/${project.id}`} className="maint-project-card">
                  <strong>{project.name}</strong>
                  <span className="muted">{project.profiles.join(", ") || "Profiles not confirmed"}</span>
                  {!project.profiles_confirmed && <span className="pill pill-warn">Confirm profiles</span>}
                </Link>
              ))}
            </div>
          </section>
        </>
      )}

      <Dialog title="Add project" open={addOpen} onClose={() => setAddOpen(false)}>
        <div className="maint-intake-tabs" role="tablist">
          <button type="button" className={intake === "github" ? undefined : "secondary"} onClick={() => setIntake("github")}>
            GitHub
          </button>
          <button type="button" className={intake === "zip" ? undefined : "secondary"} onClick={() => setIntake("zip")}>
            ZIP
          </button>
        </div>
        {error && <p className="error">{error}</p>}
        {intake === "github" ? (
          <form className="maint-form" onSubmit={(event) => void addGithub(event)}>
            <label htmlFor="github-name">Project name</label>
            <input id="github-name" value={githubName} onChange={(event) => setGithubName(event.target.value)} required />
            <label htmlFor="github-repo">Repository</label>
            <input id="github-repo" value={repo} onChange={(event) => setRepo(event.target.value)} placeholder="owner/name" required />
            <button type="submit" disabled={busy}>
              Connect repository
            </button>
          </form>
        ) : (
          <form className="maint-form" onSubmit={(event) => void addZip(event)}>
            <label htmlFor="zip-name">Project name</label>
            <input id="zip-name" value={zipName} onChange={(event) => setZipName(event.target.value)} placeholder="Uses the file name if empty" />
            <label htmlFor="zip-file">ZIP file</label>
            <input id="zip-file" name="zip" type="file" accept=".zip,application/zip" required />
            <button type="submit" disabled={busy}>
              Upload ZIP
            </button>
          </form>
        )}
      </Dialog>
    </div>
  );
}

function TicketColumn({ title, rows }: { title: string; rows: Ticket[] }) {
  return (
    <section className={`card${title === "Running" && rows.length > 0 ? " is-running" : ""}`}>
      <h3>
        {title} <span className="muted">{rows.length}</span>
      </h3>
      {rows.length === 0 && <p className="muted">None.</p>}
      <ul className="maint-plain-list">
        {rows.map((row) => (
          <li key={row.id}>
            <Link href={`/projects/${row.project_id}`}>{row.title}</Link>
            <span className="chip chip-soft">{row.kind}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
