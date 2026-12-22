"use client";

import { useCallback, useEffect, useState } from "react";
import { apiBlob, apiGet, apiPost } from "@/lib/api";

type Repository = {
  connected: boolean;
  origin: string | null;
  github_owner: string | null;
  github_repo: string | null;
  remote_url: string | null;
};

type Intelligence = {
  report: {
    file_count?: number;
    modules?: string[];
    endpoints?: string[];
    tests?: string[];
    known_issues?: string[];
    schemas?: string[];
  } | null;
};

type ChangeKind = "added" | "edited" | "removed";
type Source = { branch: string; base: string | null; files: string[]; changes: Record<string, ChangeKind>; branches: string[] };
type PreviewLine = { text: string; kind: "same" | ChangeKind };
type FilePreview = {
  path: string;
  content: string;
  binary: boolean;
  truncated: boolean;
  size: number;
  change: ChangeKind | null;
  lines: PreviewLine[];
};
type Commit = { sha: string; date: string; subject: string; refs: string };
type BranchSync = { branch: string; sha: string; on_github: boolean; remote_sha: string | null };
type Commits = { commits: Commit[]; branches: BranchSync[] };
type TreeNode = { name: string; path: string; folders: TreeNode[]; files: string[] };

function buildTree(files: string[]): TreeNode {
  const root: TreeNode = { name: "", path: "", folders: [], files: [] };
  for (const file of files) {
    const parts = file.split("/").filter(Boolean);
    let node = root;
    for (const part of parts.slice(0, -1)) {
      let next = node.folders.find((folder) => folder.name === part);
      if (!next) {
        next = { name: part, path: node.path ? `${node.path}/${part}` : part, folders: [], files: [] };
        node.folders.push(next);
      }
      node = next;
    }
    const name = parts[parts.length - 1];
    if (name) node.files.push(name);
  }
  return root;
}

function folderChanged(path: string, changes: Record<string, ChangeKind>): boolean {
  const prefix = `${path}/`;
  return Object.keys(changes).some((file) => file === path || file.startsWith(prefix));
}

function ChangeMark() {
  return (
    <span className="source-changed" title="Changed" aria-label="Changed">
      !
    </span>
  );
}

function FileTree({
  node,
  selected,
  changes,
  onSelect,
}: {
  node: TreeNode;
  selected: string | null;
  changes: Record<string, ChangeKind>;
  onSelect: (path: string) => void;
}) {
  return (
    <ul className="source-tree">
      {node.folders.map((folder) => (
        <li key={folder.path}>
          <details open>
            <summary>
              {folder.name}
              {folderChanged(folder.path, changes) ? <ChangeMark /> : null}
            </summary>
            <FileTree node={folder} selected={selected} changes={changes} onSelect={onSelect} />
          </details>
        </li>
      ))}
      {node.files.map((name) => {
        const path = node.path ? `${node.path}/${name}` : name;
        const change = changes[path];
        const className = [path === selected ? "is-selected" : "", change ? `is-${change}` : ""].filter(Boolean).join(" ");
        return (
          <li key={path}>
            <button type="button" className={className} onClick={() => onSelect(path)}>
              {name}
              {change ? <ChangeMark /> : null}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export function RepositoryPanel({ projectId, maintenance = false }: { projectId: string; maintenance?: boolean }) {
  const [repo, setRepo] = useState<Repository | null>(null);
  const [intel, setIntel] = useState<Intelligence["report"]>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [branch, setBranch] = useState("develop");
  const [source, setSource] = useState<Source | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [preview, setPreview] = useState<FilePreview | null>(null);
  const [commits, setCommits] = useState<Commits | null>(null);
  const [loading, setLoading] = useState(true);
  const [previewLoading, setPreviewLoading] = useState(false);

  const load = useCallback(async () => {
    const [repository, intelligence] = await Promise.all([
      apiGet<Repository>(`/projects/${projectId}/repository`),
      apiGet<Intelligence>(`/projects/${projectId}/intelligence`),
    ]);
    setRepo(repository);
    setIntel(intelligence.report);
    if (!maintenance) return;
    const [nextSource, nextCommits] = await Promise.all([
      apiGet<Source>(`/maintenance/${projectId}/source?branch=${encodeURIComponent(branch)}`),
      apiGet<Commits>(`/maintenance/${projectId}/commits`),
    ]);
    setSource(nextSource);
    setCommits(nextCommits);
    setSelected((current) => (current && nextSource.files.includes(current) ? current : nextSource.files[0] ?? null));
  }, [projectId, maintenance, branch]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    void load()
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Load failed");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [load]);

  useEffect(() => {
    if (!maintenance || !selected) {
      setPreview(null);
      setPreviewLoading(false);
      return;
    }
    let cancelled = false;
    setPreviewLoading(true);
    void apiGet<FilePreview>(
      `/maintenance/${projectId}/source/file?branch=${encodeURIComponent(branch)}&path=${encodeURIComponent(selected)}`,
    )
      .then((file) => {
        if (!cancelled) setPreview(file);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Preview failed");
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [maintenance, projectId, branch, selected]);

  async function connect(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/projects/${projectId}/repository`, { repo: value.trim() });
      setValue("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connect failed");
    } finally {
      setBusy(false);
    }
  }

  async function rescan() {
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<Intelligence>(`/projects/${projectId}/intelligence`, {});
      setIntel(result.report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  async function downloadSource() {
    setBusy(true);
    setError(null);
    try {
      const blob = await apiBlob(`/maintenance/${projectId}/source/download?branch=${encodeURIComponent(branch)}`);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${branch.replace("/", "-")}-source.zip`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card repository-panel">
      <h3>Repository</h3>
      {loading && (
        <div className="repository-loading" role="status" aria-live="polite">
          <span className="repository-spinner" aria-hidden="true" />
          <strong>Loading repository</strong>
          <p>Reading the files and commits. This can take a moment.</p>
        </div>
      )}
      {!loading && repo?.connected ? (
        <p>
          {repo.github_owner}/{repo.github_repo}
          <span className="muted"> · {repo.origin === "connected" ? "connected" : "created by AppForge"}</span>
        </p>
      ) : !loading ? (
        <p className="muted">No repository is connected yet.</p>
      ) : null}
      {!loading && repo?.origin !== "connected" && (
        <form onSubmit={connect}>
          <div className="field">
            <label htmlFor="connect-repo">Connect existing repository</label>
            <input
              id="connect-repo"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              placeholder="owner/name"
            />
          </div>
          <button type="submit" disabled={busy || !value.trim()}>
            {busy ? "Connecting…" : "Connect"}
          </button>
        </form>
      )}
      {!loading && repo?.connected && (
        <p>
          <button type="button" className="secondary" disabled={busy} onClick={() => void rescan()}>
            Scan repository
          </button>
        </p>
      )}
      {!loading && intel && (
        <div className="intel-report">
          <p>
            {intel.file_count ?? 0} files · {(intel.modules ?? []).length} modules · {(intel.tests ?? []).length} tests
          </p>
          {(intel.endpoints ?? []).length > 0 && (
            <p className="muted">Endpoints: {(intel.endpoints ?? []).slice(0, 8).join(", ")}</p>
          )}
          {(intel.known_issues ?? []).length > 0 && (
            <p className="muted">Known issues: {(intel.known_issues ?? []).slice(0, 5).join("; ")}</p>
          )}
        </div>
      )}
      {maintenance && source && !loading && (
        <div className="source-browser">
          <div className="source-toolbar">
            <label htmlFor="source-branch">Branch</label>
            <select id="source-branch" value={branch} onChange={(event) => setBranch(event.target.value)}>
              {(source.branches.length ? source.branches : ["develop"]).map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
            <button type="button" disabled={busy} onClick={() => void downloadSource()}>
              Download source
            </button>
            <span className="source-legend">
              <span className="is-added">Added</span>
              <span className="is-edited">Edited</span>
              <span className="is-removed">Removed</span>
            </span>
          </div>
          <p className="muted">
            Changed rows are compared with the previous completed version{source.base ? ` (${source.base === "develop" ? "develop" : source.base.slice(0, 8)})` : ""}.
          </p>
          <div className="source-split">
            <div className="source-files">
              <FileTree node={buildTree(source.files)} selected={selected} changes={source.changes ?? {}} onSelect={setSelected} />
            </div>
            <div className="source-preview">
              <h4>{selected ?? "Preview"}</h4>
              {previewLoading ? (
                <div className="repository-loading is-compact" role="status" aria-live="polite">
                  <span className="repository-spinner" aria-hidden="true" />
                  <strong>Loading file</strong>
                  <p>Preparing the preview.</p>
                </div>
              ) : preview?.binary ? (
                <p className="muted">This file is binary. Download the source to open it.</p>
              ) : preview?.lines?.length ? (
                <pre className="source-lines">
                  {preview.lines.map((line, index) => (
                    <span key={`${index}-${line.kind}`} className={line.kind === "same" ? "source-line" : `source-line is-${line.kind}`}>
                      {line.text || " "}
                    </span>
                  ))}
                </pre>
              ) : (
                <pre>{preview?.content || "Select a file to preview it."}</pre>
              )}
              {preview?.truncated && <p className="muted">Preview is truncated.</p>}
            </div>
          </div>
        </div>
      )}
      {maintenance && commits && !loading && (
        <div className="project-commits">
          <h4>Commits</h4>
          {commits.branches.length > 0 && (
            <ul className="maint-plain-list">
              {commits.branches.map((row) => (
                <li key={row.branch}>
                  {row.branch} · {row.sha.slice(0, 8)} · {row.on_github ? "on GitHub" : "local only"}
                </li>
              ))}
            </ul>
          )}
          {commits.commits.length === 0 ? (
            <p className="muted">No commits yet.</p>
          ) : (
            <ul className="maint-plain-list maint-scroll">
              {commits.commits.map((commit) => (
                <li key={commit.sha}>
                  {commit.sha.slice(0, 8)} {commit.subject}
                  {commit.refs ? <span className="muted"> · {commit.refs}</span> : null}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
