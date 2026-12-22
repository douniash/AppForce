"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";
import { readableParagraphs } from "@/lib/agent-text";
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

type ChatMessage = { id: string; role: string; content: string };
type ProcessStep = { id: string; title: string; detail: string; status: string };
type AgentQuestion = { id: string; text: string; answer: string | null };
type Investigation = {
  messages: ChatMessage[];
  steps: ProcessStep[];
  questions: AgentQuestion[];
  status: string;
  resolution: string | null;
};

const emptyInvestigation: Investigation = {
  messages: [],
  steps: [],
  questions: [],
  status: "idle",
  resolution: null,
};

function ReadableText({ text }: { text: string }) {
  const paragraphs = readableParagraphs(text);
  if (paragraphs.length === 0) return null;
  return (
    <div className="agent-readable">
      {paragraphs.map((paragraph, index) => (
        <p key={`${index}-${paragraph.slice(0, 24)}`}>{paragraph}</p>
      ))}
    </div>
  );
}

export default function NotificationsPage() {
  const [rows, setRows] = useState<Notification[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Notification | null>(null);
  const [investigation, setInvestigation] = useState<Investigation>(emptyInvestigation);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);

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

  async function openInvestigation(row: Notification) {
    setSelected(row);
    setError(null);
    setBusy(true);
    try {
      if (!row.read_at) await apiPost(`/notifications/${row.id}/read`, {});
      const existing = await apiGet<Investigation>(`/notifications/${row.id}/messages`);
      if (existing.messages.length === 0) {
        const started = await apiPost<Investigation>(`/notifications/${row.id}/messages`, {
          content: "Investigate this notification and solve the cause.",
        });
        setInvestigation(started);
      } else {
        setInvestigation(existing);
      }
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start the investigation");
    } finally {
      setBusy(false);
    }
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    if (!selected || !draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const next = await apiPost<Investigation>(`/notifications/${selected.id}/messages`, {
        content: draft.trim(),
      });
      setInvestigation(next);
      setDraft("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not send the message");
    } finally {
      setBusy(false);
    }
  }

  const openQuestions = investigation.questions.filter((question) => !question.answer);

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
      <div className="notification-split">
        <div className="notification-pane">
          {rows.length === 0 && !error && <p className="muted">No notifications yet.</p>}
          <ul className="notification-list">
            {rows.map((row) => (
              <li key={row.id} className={`card ${row.read_at ? "" : "notification-unread"}${selected?.id === row.id ? " is-selected" : ""}`}>
                <div className="factory-task-row">
                  <strong>{row.title}</strong>
                  <span className="chip chip-soft">{row.type}</span>
                  {!row.read_at && <span className="pill pill-warn">Unread</span>}
                </div>
                <p>{row.body}</p>
                <p className="muted">{new Date(row.created_at).toLocaleString()}</p>
                <div className="notification-actions">
                  {row.project_id && <Link href={`/projects/${row.project_id}`}>Open project</Link>}
                  {!row.read_at && (
                    <button type="button" onClick={() => void markRead(row.id)}>
                      Mark read
                    </button>
                  )}
                  <button type="button" disabled={busy} onClick={() => void openInvestigation(row)}>
                    Investigate
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <aside className="card notification-chat" aria-label="Notification investigation">
          {selected ? (
            <>
              <div className="maint-chat-head">
                <h3>Investigate</h3>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    setSelected(null);
                    setInvestigation(emptyInvestigation);
                  }}
                >
                  Close
                </button>
              </div>
              <p className="muted">{selected.title}</p>
              {investigation.status !== "idle" && (
                <p className="muted">Status: {investigation.status}</p>
              )}
              {busy && <p className="muted">The notification agent is working on this notice.</p>}
              <section className="notification-process" aria-label="Agent process">
                <h4>Process</h4>
                {investigation.steps.length === 0 && !busy && <p className="muted">No process yet.</p>}
                <ol>
                  {investigation.steps.map((step) => (
                    <li key={step.id} className={step.status === "waiting" ? "is-waiting" : ""}>
                      <strong>{step.title}</strong>
                      {step.detail && <ReadableText text={step.detail} />}
                    </li>
                  ))}
                </ol>
              </section>
              <section className="notification-questions" aria-label="Agent questions">
                <h4>Questions</h4>
                {investigation.questions.length === 0 && <p className="muted">No questions yet.</p>}
                <ul>
                  {investigation.questions.map((question) => (
                    <li key={question.id}>
                      <ReadableText text={question.text} />
                      <p className="muted">{question.answer ? `Answer: ${question.answer}` : "Waiting for an answer"}</p>
                    </li>
                  ))}
                </ul>
              </section>
              {investigation.resolution && (
                <section className="notification-resolution">
                  <h4>Resolution</h4>
                  <ReadableText text={investigation.resolution} />
                </section>
              )}
              <div className="maint-chat-log">
                {investigation.messages.length === 0 && !busy && <p className="muted">No conversation yet.</p>}
                {investigation.messages.map((message) => (
                  <div key={message.id} className={`chat-bubble chat-${message.role === "agent" ? "assistant" : "user"}`}>
                    <span className="chat-role">{message.role === "agent" ? "Notification agent" : "You"}</span>
                    <ReadableText text={message.content} />
                  </div>
                ))}
              </div>
              <form className="maint-form" onSubmit={(event) => void sendChat(event)}>
                <label htmlFor="notification-chat">
                  {openQuestions.length > 0 ? "Answer the open question" : "Message"}
                </label>
                <textarea id="notification-chat" value={draft} onChange={(event) => setDraft(event.target.value)} required />
                <button type="submit" disabled={busy || !draft.trim()}>
                  Send
                </button>
              </form>
            </>
          ) : (
            <p className="muted">Choose Investigate on a notice to open the notification agent here.</p>
          )}
        </aside>
      </div>
    </>
  );
}
