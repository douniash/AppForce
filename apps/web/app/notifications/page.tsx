"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";
import { ChannelsForm } from "./channels-form";

type Summary = {
  date: string;
  count: number;
  unread: number;
  by_type: Record<string, number>;
};

type Notification = {
  id: string;
  project_id: string | null;
  type: string;
  title: string;
  body: string;
  read_at: string | null;
  created_at: string;
};

export default function NotificationsPage() {
  const [rows, setRows] = useState<Notification[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [items, daily] = await Promise.all([
      apiGet<Notification[]>("/notifications"),
      apiGet<Summary>("/notifications/summary"),
    ]);
    setRows(items);
    setSummary(daily);
  }, []);

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [load]);

  async function markRead(id: string) {
    await apiPost(`/notifications/${id}/read`, {});
    await load();
  }

  return (
    <>
      <h2>Notifications</h2>
      <p className="muted">In-app notices for approvals, failed tasks, and budget limits.</p>
      <ChannelsForm />
      {summary && (
        <section className="card notification-today">
          <p className="studio-eyebrow">Daily summary</p>
          <h3>Today</h3>
          <p>
            {summary.count} notices, {summary.unread} unread on {summary.date}.
          </p>
        </section>
      )}
      {error && <p className="error">{error}</p>}
      {rows.length === 0 && !error && <p className="muted">No notifications yet.</p>}
      <ul className="notification-list">
        {rows.map((row) => (
          <li key={row.id} className={`card ${row.read_at ? "" : "notification-unread"}`}>
            <div className="factory-task-row">
              <strong>{row.title}</strong>
              <span className="chip chip-soft">{row.type}</span>
              {!row.read_at && <span className="pill pill-warn">Unread</span>}
            </div>
            <p>{row.body}</p>
            <p className="muted">{new Date(row.created_at).toLocaleString()}</p>
            <div className="factory-task-row">
              {row.project_id && <Link href={`/projects/${row.project_id}`}>Open project</Link>}
              {!row.read_at && (
                <button type="button" onClick={() => void markRead(row.id)}>
                  Mark read
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
