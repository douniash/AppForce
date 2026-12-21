"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";

type FilterId = "all" | "warnings" | "errors" | "approvals" | "commands" | "rerun" | "agents";

type EventRow = {
  id: string;
  at: string;
  level: string;
  category: string;
  title: string;
  detail: string | null;
  project_id: string | null;
  project_name: string | null;
  agent_key: string | null;
  task_id: string | null;
  task_key: string | null;
  can_rerun: boolean;
};

type StuckRow = {
  id: string;
  kind: string;
  title: string;
  detail: string | null;
  project_id: string | null;
  project_name: string | null;
  task_id: string | null;
  can_rerun: boolean;
};

type BoardTask = {
  id: string;
  key: string;
  title: string;
  agent_key: string;
  status: string;
  last_error: string | null;
  can_rerun: boolean;
};

type Board = {
  run_id: string;
  project_id: string;
  project_name: string;
  status: string;
  template_key: string;
  tasks: BoardTask[];
};

type EventsPayload = {
  generated_at: string;
  counts: Record<string, number>;
  page: number;
  page_size: number;
  total: number;
  runs: Board[];
  stuck: StuckRow[];
  events: EventRow[];
};

const PAGE_SIZE = 15;

const FILTER_GROUPS: {
  label: string;
  items: { id: FilterId; label: string; tone?: "warn" | "bad" }[];
}[] = [
  { label: "Overview", items: [{ id: "all", label: "All" }] },
  {
    label: "Problems",
    items: [
      { id: "warnings", label: "Warnings", tone: "warn" },
      { id: "errors", label: "Errors", tone: "bad" },
    ],
  },
  {
    label: "Waiting",
    items: [
      { id: "approvals", label: "Approvals", tone: "warn" },
      { id: "rerun", label: "Re-run" },
    ],
  },
  {
    label: "Activity",
    items: [
      { id: "commands", label: "Commands" },
      { id: "agents", label: "Agents" },
    ],
  },
];

function pageWindow(current: number, pages: number): Array<number | "gap"> {
  if (pages <= 7) return Array.from({ length: pages }, (_, index) => index + 1);
  const items: Array<number | "gap"> = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(pages - 1, current + 1);
  if (start > 2) items.push("gap");
  for (let index = start; index <= end; index += 1) items.push(index);
  if (end < pages - 1) items.push("gap");
  items.push(pages);
  return items;
}

function formatWhen(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function EventsClient() {
  const [filter, setFilter] = useState<FilterId>("all");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<EventsPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyTask, setBusyTask] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(async (next: FilterId, nextPage: number) => {
    const payload = await apiGet<EventsPayload>(
      `/events?kind=${next}&page=${nextPage}&page_size=${PAGE_SIZE}`,
    );
    setData(payload);
    setError(null);
  }, []);

  useEffect(() => {
    const refresh = () => {
      void load(filter, page).catch((cause) =>
        setError(cause instanceof Error ? cause.message : "Load failed"),
      );
    };
    refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => window.clearInterval(timer);
  }, [filter, page, load]);

  function chooseFilter(next: FilterId) {
    setFilter(next);
    setPage(1);
    setOpenId(null);
  }

  async function rerun(taskId: string) {
    setBusyTask(taskId);
    setError(null);
    try {
      await apiPost(`/tasks/${taskId}/rerun`);
      await load(filter, page);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Re-run failed");
    } finally {
      setBusyTask(null);
    }
  }

  const counts = data?.counts ?? {};
  const total = data?.total ?? 0;
  const pageSize = data?.page_size || PAGE_SIZE;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const rangeStart = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const rangeEnd = Math.min(page * pageSize, total);

  return (
    <>
      <div className="events-filterbar">
        {FILTER_GROUPS.map((group) => (
          <div key={group.label} className="events-filter-group">
            <span className="events-filter-label">{group.label}</span>
            <div role="tablist" aria-label={group.label}>
              {group.items.map((item) => {
                const count = counts[item.id];
                const active = filter === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={[
                      active ? "active" : "",
                      item.tone ? `tone-${item.tone}` : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    aria-pressed={active}
                    onClick={() => chooseFilter(item.id)}
                  >
                    {item.label}
                    <span className={`events-count${count === 0 ? " is-zero" : ""}`}>
                      {count ?? "–"}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {error && <p className="error">{error}</p>}

      {data && data.stuck.length > 0 && (
        <section className="card events-stuck">
          <h3>Needs attention</h3>
          <ul className="events-stuck-list">
            {data.stuck.map((row) => (
              <li key={row.id}>
                <div className="events-row-main">
                  <span className={`pill ${row.kind === "approval" ? "pill-warn" : "bad"}`}>
                    {row.kind}
                  </span>
                  <strong>{row.title}</strong>
                  {row.project_id && (
                    <Link href={`/projects/${row.project_id}`}>{row.project_name ?? "Project"}</Link>
                  )}
                  {row.kind === "approval" && <Link href="/approvals">Review</Link>}
                </div>
                {row.detail && <p className="muted events-detail">{row.detail}</p>}
                {row.can_rerun && row.task_id && (
                  <button
                    type="button"
                    disabled={busyTask === row.task_id}
                    onClick={() => void rerun(row.task_id as string)}
                  >
                    {busyTask === row.task_id ? "Queuing…" : "Re-run agent"}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {data && data.runs.length > 0 && (
        <section className="card">
          <h3>Factory runs</h3>
          {data.runs.map((run) => (
            <article key={run.run_id} className="events-run">
              <div className="events-row-main">
                <Link href={`/projects/${run.project_id}`}>{run.project_name}</Link>
                <span className={`pill ${run.status === "failed" ? "bad" : run.status === "succeeded" ? "ok" : ""}${run.status === "running" ? " is-running" : ""}`}>
                  {run.status}
                </span>
                <span className="chip chip-soft">{run.template_key}</span>
              </div>
              <ol className="events-tasks">
                {run.tasks.map((task) => (
                  <li key={task.id} className={`events-task status-${task.status}`}>
                    <span className="events-task-key">{task.key}</span>
                    <span className="chip chip-soft">{task.agent_key}</span>
                    <span className={`pill${task.status === "running" ? " is-running" : ""}`}>{task.status}</span>
                    {task.can_rerun && (
                      <button
                        type="button"
                        className="secondary"
                        disabled={busyTask === task.id}
                        onClick={() => void rerun(task.id)}
                      >
                        {busyTask === task.id ? "Queuing…" : "Re-run"}
                      </button>
                    )}
                    {task.last_error && <p className="error events-detail">{task.last_error}</p>}
                  </li>
                ))}
              </ol>
            </article>
          ))}
        </section>
      )}

      <section className="card">
        <header className="events-log-head">
          <h3>Activity</h3>
          {data && (
            <span className="muted">
              {total === 0 ? "No events" : `Showing ${rangeStart}–${rangeEnd} of ${total}`}
              {" · "}
              Updated {formatWhen(data.generated_at)}
            </span>
          )}
        </header>
        {!data ? (
          <p className="muted">Loading events…</p>
        ) : data.events.length === 0 ? (
          <p className="muted">Nothing in this filter.</p>
        ) : (
          <ul className="events-log">
            {data.events.map((row) => (
              <li key={row.id} className={`events-log-row level-${row.level}`}>
                <div className="events-row-main">
                  <button
                    type="button"
                    className="btn-ghost events-log-toggle"
                    onClick={() => setOpenId(openId === row.id ? null : row.id)}
                  >
                    <time dateTime={row.at}>{formatWhen(row.at)}</time>
                    <span className={`pill ${row.level === "error" ? "bad" : row.level === "warning" ? "pill-warn" : ""}`}>
                      {row.level}
                    </span>
                    <span className="chip chip-soft">{row.category}</span>
                    <span className="events-title">{row.title}</span>
                  </button>
                  {row.project_id && (
                    <Link href={`/projects/${row.project_id}`}>{row.project_name ?? "Project"}</Link>
                  )}
                </div>
                {openId === row.id && row.detail && (
                  <pre className="events-pre">{row.detail}</pre>
                )}
                {row.can_rerun && row.task_id && (
                  <button
                    type="button"
                    className="secondary"
                    disabled={busyTask === row.task_id}
                    onClick={() => void rerun(row.task_id as string)}
                  >
                    {busyTask === row.task_id ? "Queuing…" : "Re-run agent"}
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {data && total > pageSize && (
          <nav className="events-pager" aria-label="Activity pages">
            <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            <div className="events-pager-pages">
              {pageWindow(page, pageCount).map((item, index) =>
                item === "gap" ? (
                  <span key={`gap-${index}`} className="events-pager-gap">
                    …
                  </span>
                ) : (
                  <button
                    key={item}
                    type="button"
                    className={item === page ? "active" : undefined}
                    aria-current={item === page ? "page" : undefined}
                    onClick={() => setPage(item)}
                  >
                    {item}
                  </button>
                ),
              )}
            </div>
            <button
              type="button"
              disabled={page >= pageCount}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </nav>
        )}
      </section>
    </>
  );
}
