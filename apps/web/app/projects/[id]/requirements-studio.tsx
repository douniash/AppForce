"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";
import { InvolvementForm, type Interaction } from "./involvement-form";

type Message = { id: string; role: string; content: string; created_at: string };
type Item = {
  id: string;
  type: string;
  title: string;
  body: string;
  severity: string;
  sort_order: number;
};

type Version = {
  id: string;
  project_id: string;
  number: number;
  status: string;
  plan_summary: string | null;
  items: Item[];
  messages: Message[];
  pending_interactions: Interaction[];
  can_submit: boolean;
  critical_open_count: number;
};

type Session = {
  project_id: string;
  project_status: string;
  version: Version;
};

type Project = {
  id: string;
  name: string;
  status: string;
  budget_eur: number;
  profiles: { profile_key: string }[];
};

export function RequirementsStudio({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [feedback, setFeedback] = useState("");
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showChat, setShowChat] = useState(false);

  const refresh = useCallback(async () => {
    const p = await apiGet<Project>(`/projects/${projectId}`);
    setProject(p);
    const s = await apiPost<Session>(`/projects/${projectId}/requirement-sessions`);
    setSession(s);
  }, [projectId]);

  useEffect(() => {
    void refresh().catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load"),
    );
  }, [refresh]);

  const v = session?.version;
  const openQuestions = useMemo(() => {
    if (!v) return [];
    return v.items
      .filter((i) => i.type === "open_question" && i.severity === "critical")
      .map((i) => ({ id: i.id, title: i.title, body: i.body }));
  }, [v]);

  const capturedItems = useMemo(() => {
    if (!v) return [];
    return v.items.filter((i) => i.type !== "interaction");
  }, [v]);

  async function submitInvolvement() {
    if (!session || !v) return;
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, string | string[]> = { ...answers };
      for (const q of openQuestions) {
        const key = `oq:${q.id}`;
        if (payload[key] && typeof payload[key] === "string") {
          payload[q.id] = payload[key];
          delete payload[key];
        }
      }
      await apiPost<Version>(`/requirement-versions/${v.id}/responses`, {
        answers: payload,
        feedback: feedback.trim() || null,
      });
      setFeedback("");
      setAnswers({});
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Send failed");
    } finally {
      setBusy(false);
    }
  }

  async function submitPlan() {
    if (!session || !v) return;
    setBusy(true);
    setError(null);
    try {
      await apiPost<Version>(`/requirement-versions/${v.id}/submit`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusy(false);
    }
  }

  if (!project || !session || !v) {
    return <p className="muted">{error ? <span className="error">{error}</span> : "Loading…"}</p>;
  }

  const locked = v.status !== "open";
  const interactions = v.pending_interactions ?? [];

  return (
    <>
      <div className="card project-hero">
        <h2>{project.name}</h2>
        <p className="muted">
          Status <span className="pill">{session.project_status}</span> · Requirements v{v.number}{" "}
          · <span className="pill">{v.status}</span>
        </p>
        {v.critical_open_count > 0 && (
          <p className="involvement-banner">
            {v.critical_open_count} item(s) need your input before you can submit the plan.
          </p>
        )}
      </div>

      <div className="studio-layout">
        <div className="card involvement-card">
          <InvolvementForm
            interactions={interactions}
            openQuestions={openQuestions}
            feedback={feedback}
            onFeedbackChange={setFeedback}
            answers={answers}
            onAnswersChange={setAnswers}
            disabled={locked}
            busy={busy}
            onSubmit={() => void submitInvolvement()}
          />
          {error && <p className="error">{error}</p>}
        </div>

        <div className="studio-side">
          <div className="card">
            <h3>Captured requirements</h3>
            {capturedItems.length === 0 ? (
              <p className="muted">Goals and details appear here as you answer.</p>
            ) : (
              <ul className="req-list">
                {capturedItems.map((item) => (
                  <li key={item.id}>
                    <span className="pill">{item.type}</span>
                    {item.severity === "critical" && item.type === "open_question" && (
                      <span className="pill pill-warn">needs answer</span>
                    )}
                    <strong>{item.title}</strong>
                    <p className="muted">{item.body}</p>
                  </li>
                ))}
              </ul>
            )}
            {v.can_submit && (
              <button type="button" className="submit-plan" onClick={() => void submitPlan()} disabled={busy}>
                Submit for plan approval
              </button>
            )}
          </div>

          <div className="card">
            <button
              type="button"
              className="secondary chat-toggle"
              onClick={() => setShowChat((x) => !x)}
            >
              {showChat ? "Hide conversation" : "Show conversation with analyst"}
            </button>
            {showChat && (
              <div className="chat-log compact">
                {v.messages.map((m) => (
                  <div key={m.id} className={`chat-bubble chat-${m.role}`}>
                    <span className="chat-role">{m.role}</span>
                    <p>{m.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {v.plan_summary && (
        <div className="card">
          <h3>Implementation plan</h3>
          <pre className="plan-preview">{v.plan_summary}</pre>
        </div>
      )}
    </>
  );
}