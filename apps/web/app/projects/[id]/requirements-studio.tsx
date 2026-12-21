"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { apiGet, apiPost } from "@/lib/api";
import { confirmDeleteProject, deleteProjectById } from "../delete-project";
import { apiPostAnalystStream, livePreviewFromStream } from "@/lib/stream";
import { InvolvementForm, type Interaction } from "./involvement-form";
import { ProjectActivity } from "./project-activity";
import { StudioProgress, type InvolvementProgress } from "./studio-progress";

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
  involvement_progress: InvolvementProgress;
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
  category: string;
  status: string;
  budget_eur: number;
  cost_month_eur: number;
  cost_actual_eur: number;
  profiles: { profile_key: string }[];
};

type StudioTab = "action" | "requirements" | "plan";

const FORM_ID = "studio-involvement-form";

export function RequirementsStudio({
  projectId,
  children,
  embedded = false,
}: {
  projectId: string;
  children?: ReactNode;
  embedded?: boolean;
}) {
  const [project, setProject] = useState<Project | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [feedback, setFeedback] = useState("");
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const router = useRouter();
  const [streamBuffer, setStreamBuffer] = useState("");
  const [livePreview, setLivePreview] = useState<string | null>(null);
  const [tab, setTab] = useState<StudioTab>("action");
  const [drawer, setDrawer] = useState<"history" | null>(null);
  const [expandedTypes, setExpandedTypes] = useState<Record<string, boolean>>({});
  const [planNotice, setPlanNotice] = useState<string | null>(null);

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

  const groupedRequirements = useMemo(() => {
    const map = new Map<string, Item[]>();
    for (const item of capturedItems) {
      const list = map.get(item.type) ?? [];
      list.push(item);
      map.set(item.type, list);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [capturedItems]);

  const pendingCount =
    (v?.pending_interactions?.length ?? 0) + openQuestions.length;

  useEffect(() => {
    if (pendingCount > 0) setTab("action");
  }, [pendingCount]);

  async function submitInvolvement() {
    if (!session || !v) return;
    setBusy(true);
    setError(null);
    setStreamBuffer("");
    setLivePreview("Analyst is thinking…");

    try {
      const payload: Record<string, string | string[]> = { ...answers };
      for (const q of openQuestions) {
        const key = `oq:${q.id}`;
        if (payload[key] && typeof payload[key] === "string") {
          payload[q.id] = payload[key];
          delete payload[key];
        }
      }
      let accumulated = "";
      let streamFailed: string | null = null;
      await apiPostAnalystStream(
        `/requirement-versions/${v.id}/responses/stream`,
        { answers: payload, feedback: feedback.trim() || null },
        (event) => {
          if (event.type === "status") setLivePreview("Analyst is thinking…");
          if (event.type === "delta") {
            accumulated += event.text;
            setStreamBuffer(accumulated);
            setLivePreview(livePreviewFromStream(accumulated));
          }
          if (event.type === "error") streamFailed = event.message;
          if (event.type === "complete") {
            const version = event.version as Version;
            setSession({
              project_id: session.project_id,
              project_status: event.project_status,
              version,
            });
            setProject((prev) =>
              prev ? { ...prev, status: event.project_status } : prev,
            );
            setFeedback("");
            setAnswers({});
            setLivePreview(null);
            setStreamBuffer("");
            void apiGet<Project>(`/projects/${projectId}`).then(setProject);
            window.dispatchEvent(new CustomEvent("inbox-changed"));
          }
        },
      );
      if (streamFailed) throw new Error(streamFailed);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Send failed");
      setLivePreview(null);
      setStreamBuffer("");
    } finally {
      setBusy(false);
    }
  }

  async function skipToPlan() {
    if (!session || !v) return;
    if (
      !window.confirm(
        "Skip all remaining Analyst prompts and submit the implementation plan for approval? Open items will be marked as waived.",
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiPost<Version>(`/requirement-versions/${v.id}/skip-to-plan`);
      await refresh();
      setTab("plan");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Skip failed");
    } finally {
      setBusy(false);
    }
  }

  async function refreshPlan() {
    if (!v) return;
    setBusy(true);
    setError(null);
    setPlanNotice(null);
    try {
      const updated = await apiPost<Version>(`/requirement-versions/${v.id}/regenerate-plan`, {});
      setSession((prev) =>
        prev ? { ...prev, project_status: prev.project_status, version: updated } : prev,
      );
      setTab("plan");
      const chars = updated.plan_summary?.length ?? 0;
      setPlanNotice(
        chars > 0
          ? `Plan updated (${chars.toLocaleString()} characters). Scroll the preview to review your answers.`
          : "Plan was rebuilt but is empty — add requirements or answers first.",
      );
      void apiGet<Project>(`/projects/${projectId}`).then(setProject).catch(() => undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Plan refresh failed");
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
      setTab("plan");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusy(false);
    }
  }

  function toggleType(type: string) {
    setExpandedTypes((prev) => ({ ...prev, [type]: !prev[type] }));
  }

  async function deleteCurrentProject() {
    if (!project || !confirmDeleteProject(project.name)) return;
    setDeleting(true);
    setError(null);
    try {
      const result = await deleteProjectById(project.id);
      if (result.detail) {
        window.alert(result.detail);
      }
      router.push("/projects");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
      setDeleting(false);
    }
  }

  if (!project || !session || !v) {
    return (
      <>
        <p className="muted studio-loading">{error ? <span className="error">{error}</span> : "Loading…"}</p>
        {children}
      </>
    );
  }

  const locked = v.status !== "open";
  const interactions = v.pending_interactions ?? [];
  const showPlanTab =
    Boolean(v.plan_summary) ||
    v.status === "open" ||
    v.status === "awaiting_approval" ||
    v.status === "approved";

  return (
    <>
      <header className="studio-hero">
        <div className="studio-hero-glow" aria-hidden />
        <div className="studio-topbar card glass">
          <div className="studio-topbar-row">
            {!embedded && (
              <Link href="/projects" className="studio-back">
                ← Projects
              </Link>
            )}
            <div className="studio-title-block">
              <p className="studio-eyebrow">Requirements Studio</p>
              {!embedded && <h2 className="studio-title">{project.name}</h2>}
            </div>
            <div className="studio-meta">
              <span className={`chip${session.project_status === "running" ? " is-running" : ""}`}>{session.project_status}</span>
              {project.category === "maintenance" && (
                <span className="chip chip-maintenance">Maintenance</span>
              )}
              <span className="chip chip-soft">v{v.number}</span>
              <span className="chip chip-soft">{v.status}</span>
              {pendingCount > 0 && (
                <span className="chip chip-alert">{pendingCount} action needed</span>
              )}
              <button
                type="button"
                className="project-delete"
                disabled={deleting}
                onClick={() => void deleteCurrentProject()}
              >
                {deleting ? "Deleting…" : "Delete"}
              </button>
            </div>
          </div>
          <ProjectActivity projectId={projectId} />
        </div>
      </header>

      {children}

      <div className="studio-shell studio-body">
      <StudioProgress
        projectStatus={session.project_status}
        versionStatus={v.status}
        canSubmit={v.can_submit}
        progress={v.involvement_progress}
        budgetEur={project.budget_eur}
        costMonthEur={project.cost_month_eur ?? 0}
        costActualEur={project.cost_actual_eur ?? 0}
      />

      <div className="studio-toolbar card glass compact">
        <div className="studio-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "action"}
            className={tab === "action" ? "studio-tab active" : "studio-tab"}
            onClick={() => setTab("action")}
          >
            Your action
            {pendingCount > 0 && <span className="tab-count">{pendingCount}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "requirements"}
            className={tab === "requirements" ? "studio-tab active" : "studio-tab"}
            onClick={() => setTab("requirements")}
          >
            Requirements
            <span className="tab-count muted-count">{capturedItems.length}</span>
          </button>
          {showPlanTab && (
            <button
              type="button"
              role="tab"
              aria-selected={tab === "plan"}
              className={tab === "plan" ? "studio-tab active" : "studio-tab"}
              onClick={() => setTab("plan")}
            >
              Plan
            </button>
          )}
        </div>
        <button
          type="button"
          className="btn-ghost studio-drawer-btn"
          onClick={() => setDrawer("history")}
        >
          Conversation · {v.messages.length}
        </button>
      </div>

      {livePreview && (
        <div className="card analyst-live studio-live" aria-live="polite">
          <div className="analyst-live-head">
            <span className="pulse-dot" />
            <strong>Analyst</strong>
            <span className="muted">{busy ? "working…" : "done"}</span>
          </div>
          <p>{livePreview}</p>
          {streamBuffer.length > 0 && (
            <p className="muted analyst-live-hint">Requirements update when the reply finishes…</p>
          )}
        </div>
      )}

      <div className="studio-panel card elevated">
        {tab === "action" && (
          <div className="studio-panel-body">
            {v.critical_open_count > 0 && (
              <p className="involvement-banner compact">
                {v.critical_open_count} item(s) block plan submission until answered.
              </p>
            )}
            <InvolvementForm
              formId={FORM_ID}
              hideSubmit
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
          </div>
        )}

        {tab === "requirements" && (
          <div className="studio-panel-body studio-req-panel">
            {capturedItems.length === 0 ? (
              <p className="muted">No requirements yet. Use &quot;Your action&quot; to talk with the Analyst.</p>
            ) : (
              <ul className="req-accordion">
                {groupedRequirements.map(([type, items]) => {
                  const open = expandedTypes[type] ?? false;
                  return (
                    <li key={type} className="req-accordion-item">
                      <button
                        type="button"
                        className="req-accordion-trigger"
                        onClick={() => toggleType(type)}
                        aria-expanded={open}
                      >
                        <span className="chip chip-soft">{type}</span>
                        <span>{items.length} item{items.length === 1 ? "" : "s"}</span>
                        <span className="req-chevron">{open ? "▾" : "▸"}</span>
                      </button>
                      {open && (
                        <ul className="req-accordion-body">
                          {items.map((item) => (
                            <li key={item.id}>
                              <strong>{item.title}</strong>
                              <p className="muted">{item.body}</p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        )}

        {tab === "plan" && showPlanTab && (
          <div className="studio-panel-body studio-plan-panel">
            <div className="studio-plan-actions">
              <button type="button" className="secondary" onClick={() => void refreshPlan()} disabled={busy}>
                {busy ? "Updating…" : "Update plan from my answers"}
              </button>
              <p className="muted studio-plan-hint">
                Rebuilds the plan from your prompts, interview rounds, and requirements catalog.
              </p>
              {planNotice && <p className="studio-plan-notice">{planNotice}</p>}
              {error && <p className="error">{error}</p>}
            </div>
            {v.plan_summary ? (
              <pre key={v.plan_summary.length} className="plan-preview plan-preview-tall">
                {v.plan_summary}
              </pre>
            ) : (
              <p className="muted">
                No plan text yet. Use the button above to preview what will be submitted for approval.
              </p>
            )}
          </div>
        )}

        {error && <p className="error studio-panel-error">{error}</p>}
      </div>

      {!locked && (
        <footer className="studio-footer card glass">
          <div className="studio-footer-actions">
            <button
              type="submit"
              form={FORM_ID}
              disabled={busy || (pendingCount === 0 && !feedback.trim())}
            >
              {busy ? "Analyst is thinking…" : pendingCount > 0 ? "Submit answers" : "Send feedback"}
            </button>
            {v.can_submit && (
              <button type="button" className="secondary" onClick={() => void submitPlan()} disabled={busy}>
                Submit for plan approval
              </button>
            )}
            {v.status === "open" && pendingCount > 0 && (
              <button type="button" className="btn-ghost" onClick={() => void skipToPlan()} disabled={busy}>
                Skip prompts → submit plan
              </button>
            )}
          </div>
          <p className="muted studio-footer-hint">
            Conversation history opens from the toolbar — keeps this screen short.
          </p>
        </footer>
      )}

      {drawer === "history" && (
        <>
        <div className="studio-drawer-overlay" role="presentation" onClick={() => setDrawer(null)} />
        <aside className="studio-drawer" aria-label="Conversation history">
          <header className="studio-drawer-head">
            <h3>Conversation</h3>
            <button type="button" className="btn-ghost" onClick={() => setDrawer(null)}>
              Close
            </button>
          </header>
          <div className="studio-drawer-body chat-log">
            {v.messages.length === 0 ? (
              <p className="muted">No messages yet.</p>
            ) : (
              v.messages.map((m) => (
                <div key={m.id} className={`chat-bubble chat-${m.role}`}>
                  <span className="chat-role">{m.role}</span>
                  <p>{m.content}</p>
                </div>
              ))
            )}
          </div>
        </aside>
        </>
      )}
      </div>
    </>
  );
}