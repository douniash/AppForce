"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Dialog } from "@/components/Dialog";
import { apiDelete, apiGet, apiPost } from "@/lib/api";

type Ticket = {
  id: string;
  title: string;
  body: string;
  kind: string;
  status: string;
  branch: string | null;
  plan_summary: string | null;
};
type Detail = {
  id: string;
  name: string;
  profiles_confirmed: boolean;
  profiles: string[];
  scan: { profiles?: string[]; languages?: string[]; unknown?: string[]; manifests?: string[] } | null;
  repository: { origin: string | null; github_owner: string | null; github_repo: string | null; needs_storage_choice: boolean };
  tickets: Ticket[];
};
type Source = { branch: string; base: string; files: string[]; commits: { sha: string; subject: string }[]; diff: string };
type ChatMessage = { id: string; role: string; content: string };
type Preview = { url: string | null; status: string; branch: string | null; reachable?: boolean };
type Panel = "new" | "ticket" | "stack" | "profiles" | "storage" | "source" | "chat" | null;

const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  awaiting_approval: "Waiting for approval",
  running: "Running",
  blocked: "Blocked",
};

export default function MaintenanceProjectPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [kind, setKind] = useState("update");
  const [profiles, setProfiles] = useState<string[]>([]);
  const [source, setSource] = useState<Source | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [panel, setPanel] = useState<Panel>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatDraft, setChatDraft] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewBranch, setPreviewBranch] = useState("develop");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const next = await apiGet<Detail>(`/maintenance/${params.id}`);
    setDetail(next);
    setProfiles(next.scan?.profiles?.length ? next.scan.profiles : next.profiles);
    if (next.repository.needs_storage_choice) setPanel("storage");
    else if (!next.profiles_confirmed) setPanel("profiles");
    const running = next.tickets.find((ticket) => ticket.branch && (ticket.status === "running" || ticket.status === "blocked"));
    setPreviewBranch(running?.branch || "develop");
    return next;
  }, [params.id]);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load project"));
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    let timer = 0;
    async function refreshPreview() {
      try {
        const next = await apiGet<Preview>(`/maintenance/${params.id}/preview`);
        if (!cancelled) setPreview(next);
      } catch {
        if (!cancelled) setPreview({ url: null, status: "stopped", branch: null, reachable: false });
      }
    }
    void refreshPreview();
    timer = window.setInterval(() => void refreshPreview(), 4000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [params.id]);

  const selected = detail?.tickets.find((ticket) => ticket.id === selectedId) ?? null;
  const siteUp = preview?.reachable === true || (preview?.reachable === undefined && preview?.status === "running");

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  async function openTicket(event: FormEvent) {
    event.preventDefault();
    await run(() => apiPost(`/projects/${params.id}/tickets`, { title, body, kind }));
    setTitle("");
    setBody("");
    setPanel(null);
  }

  function toggleProfile(key: string) {
    setProfiles((current) => (current.includes(key) ? current.filter((item) => item !== key) : [...current, key]));
  }

  function openTicketPanel(ticket: Ticket) {
    setSelectedId(ticket.id);
    setSource(null);
    setPanel("ticket");
  }

  async function openChat(ticket: Ticket) {
    setSelectedId(ticket.id);
    setBusy(true);
    setError(null);
    try {
      const next = await apiGet<{ messages: ChatMessage[] }>(`/tickets/${ticket.id}/messages`);
      setMessages(next.messages);
      setPanel("chat");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load the conversation");
    } finally {
      setBusy(false);
    }
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    if (!selectedId || !chatDraft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const next = await apiPost<{ messages: ChatMessage[] }>(`/tickets/${selectedId}/messages`, { content: chatDraft.trim() });
      setMessages(next.messages);
      setChatDraft("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not send the message");
    } finally {
      setBusy(false);
    }
  }

  async function openSource(ticket: Ticket) {
    setBusy(true);
    setError(null);
    try {
      setSource(await apiGet<Source>(`/tickets/${ticket.id}/source`));
      setPanel("source");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load source control");
    } finally {
      setBusy(false);
    }
  }

  const repoLabel =
    detail?.repository.github_owner && detail.repository.github_repo
      ? `${detail.repository.github_owner}/${detail.repository.github_repo}`
      : detail?.repository.origin === "uploaded"
        ? "Local git"
        : "No repository yet";

  return (
    <div className="maint-page">
      <p className="maint-back">
        <Link href="/maintenance">← Maintenance</Link>
      </p>
      <header className="maint-head">
        <div>
          <h2>{detail?.name ?? "Maintenance project"}</h2>
          <div className="maint-meta">
            <span className="project-maintenance">Maintenance</span>
            <span className="chip chip-soft">{detail?.profiles.join(", ") || "Profiles pending"}</span>
            <span className="chip chip-soft">{repoLabel}</span>
          </div>
        </div>
        <div className="maint-meta">
          {detail?.scan && (
            <button type="button" className="secondary" onClick={() => setPanel("stack")}>
              Stack scan
            </button>
          )}
          {detail && !detail.profiles_confirmed && (
            <button type="button" className="secondary" onClick={() => setPanel("profiles")}>
              Confirm profiles
            </button>
          )}
          <button type="button" disabled={!detail?.profiles_confirmed} onClick={() => setPanel("new")}>
            New ticket
          </button>
        </div>
      </header>
      {detail?.profiles.includes("web-next") && (
        <section className="card maint-banner">
          <div>
            <strong className="maint-live-title">
              Live site
              <span
                className={`live-light ${siteUp ? "is-up" : "is-down"}`}
                role="status"
                aria-label={siteUp ? "Live site is running" : "Live site is down"}
              />
            </strong>
            <p className="muted">
              Opens on this computer at 127.0.0.1
              {preview?.url ? (
                <>
                  {": "}
                  <a href={preview.url} target="_blank" rel="noreferrer">
                    {preview.url}
                  </a>
                </>
              ) : (
                ". Start it to see the site."
              )}
            </p>
          </div>
          <div className="maint-meta">
            <select value={previewBranch} onChange={(event) => setPreviewBranch(event.target.value)} aria-label="Preview branch">
              <option value="develop">develop</option>
              {detail.tickets
                .filter((ticket) => ticket.branch)
                .map((ticket) => (
                  <option key={ticket.id} value={ticket.branch ?? ""}>
                    {ticket.title} · {ticket.branch}
                  </option>
                ))}
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const started = await apiPost<Preview>(`/maintenance/${params.id}/preview`, { branch: previewBranch });
                  setPreview(started);
                  if (started.url) window.open(started.url, "_blank", "noopener,noreferrer");
                })
              }
            >
              Open live site
            </button>
            {preview?.status === "running" && (
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    setPreview(await apiDelete<Preview>(`/maintenance/${params.id}/preview`));
                  })
                }
              >
                Stop preview
              </button>
            )}
          </div>
        </section>
      )}
      {error && panel === null && <p className="error">{error}</p>}

      {detail?.repository.needs_storage_choice && (
        <section className="card maint-banner">
          <p>This ZIP still needs a place to live.</p>
          <button type="button" onClick={() => setPanel("storage")}>
            Choose storage
          </button>
        </section>
      )}
      {detail && !detail.profiles_confirmed && !detail.repository.needs_storage_choice && (
        <section className="card maint-banner">
          <p>Confirm the profiles AppForge can work with before opening a ticket.</p>
          <button type="button" onClick={() => setPanel("profiles")}>
            Confirm profiles
          </button>
        </section>
      )}

      <section className="card">
        <h3>Tickets</h3>
        {detail && detail.tickets.length === 0 && <p className="muted">No open tickets. Create one to change this application.</p>}
        <div className="maint-ticket-list">
          {detail?.tickets.map((ticket) => (
            <button key={ticket.id} type="button" className="maint-ticket" onClick={() => openTicketPanel(ticket)}>
              <span>
                <strong>{ticket.title}</strong>
                <span className="muted maint-ticket-preview">{ticket.body}</span>
              </span>
              <span className="maint-meta">
                <span className="chip chip-soft">{ticket.kind}</span>
                <span className="chip">{STATUS_LABEL[ticket.status] ?? ticket.status}</span>
              </span>
            </button>
          ))}
        </div>
      </section>

      <Dialog title="New ticket" open={panel === "new"} onClose={() => setPanel(null)}>
        {error && <p className="error">{error}</p>}
        <form className="maint-form" onSubmit={(event) => void openTicket(event)}>
          <label htmlFor="ticket-title">Title</label>
          <input id="ticket-title" value={title} onChange={(event) => setTitle(event.target.value)} required />
          <label htmlFor="ticket-body">What should change</label>
          <textarea id="ticket-body" value={body} onChange={(event) => setBody(event.target.value)} required />
          <label htmlFor="ticket-kind">Kind</label>
          <select id="ticket-kind" value={kind} onChange={(event) => setKind(event.target.value)}>
            <option value="update">Update</option>
            <option value="upgrade">Upgrade</option>
            <option value="extend">Extend</option>
          </select>
          <button type="submit" disabled={busy || !detail?.profiles_confirmed}>
            Save draft ticket
          </button>
        </form>
      </Dialog>

      <Dialog title={selected?.title ?? "Ticket"} open={panel === "ticket" && selected !== null} onClose={() => setPanel(null)}>
        {selected && (
          <>
            {error && <p className="error">{error}</p>}
            <div className="maint-meta">
              <span className="chip chip-soft">{selected.kind}</span>
              <span className="chip">{STATUS_LABEL[selected.status] ?? selected.status}</span>
              {selected.branch && <span className="chip chip-soft">{selected.branch}</span>}
            </div>
            <p>{selected.body}</p>
            {selected.plan_summary && (
              <>
                <h4>Plan</h4>
                <pre className="maint-plan">{selected.plan_summary}</pre>
              </>
            )}
            <div className="dialog-actions">
              {selected.status === "draft" && (
                <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`/tickets/${selected.id}/plan`, {}))}>
                  Make plan
                </button>
              )}
              {selected.status === "awaiting_approval" && (
                <>
                  <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`/tickets/${selected.id}/decide`, { decision: "approved" }))}>
                    Approve plan
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={busy}
                    onClick={() => void run(() => apiPost(`/tickets/${selected.id}/decide`, { decision: "rejected" }))}
                  >
                    Reject plan
                  </button>
                </>
              )}
              <button type="button" className="secondary" disabled={busy} onClick={() => void openChat(selected)}>
                Talk to agent
              </button>
              {selected.branch && (
                <button type="button" className="secondary" disabled={busy} onClick={() => void openSource(selected)}>
                  Source control
                </button>
              )}
              {(selected.status === "running" || selected.status === "blocked") && (
                <>
                  <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`/tickets/${selected.id}/apply`, {}))}>
                    Apply with ticket agent
                  </button>
                  <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`/tickets/${selected.id}/complete`, {}))}>
                    Mark complete
                  </button>
                </>
              )}
            </div>
          </>
        )}
      </Dialog>

      <Dialog title="Talk to ticket agent" open={panel === "chat" && selected !== null} onClose={() => setPanel("ticket")}>
        {error && <p className="error">{error}</p>}
        <p className="muted">Conversation is optional. Ask only if the ticket needs a decision before the agent changes the code.</p>
        <div className="maint-chat">
          {messages.length === 0 && <p className="muted">No conversation yet.</p>}
          {messages.map((message) => (
            <p key={message.id} className={message.role === "agent" ? "maint-chat-agent" : "maint-chat-user"}>
              <strong>{message.role === "agent" ? "Ticket agent" : "You"}</strong>
              {message.content}
            </p>
          ))}
        </div>
        <form className="maint-form" onSubmit={(event) => void sendChat(event)}>
          <label htmlFor="ticket-chat">Message</label>
          <textarea id="ticket-chat" value={chatDraft} onChange={(event) => setChatDraft(event.target.value)} required />
          <button type="submit" disabled={busy || !chatDraft.trim()}>
            Send
          </button>
        </form>
      </Dialog>

      <Dialog title="Source control" open={panel === "source" && source !== null} onClose={() => setPanel("ticket")} wide>
        {source && (
          <>
            <p className="muted">
              Branch {source.branch} against {source.base}
            </p>
            <h4>Files</h4>
            {source.files.length === 0 ? <p className="muted">No files listed.</p> : (
              <ul className="maint-plain-list maint-scroll">
                {source.files.slice(0, 40).map((file) => (
                  <li key={file}>{file}</li>
                ))}
              </ul>
            )}
            <h4>Commits</h4>
            {source.commits.length === 0 && <p className="muted">No commits on this ticket branch yet.</p>}
            <ul className="maint-plain-list">
              {source.commits.map((commit) => (
                <li key={commit.sha}>
                  {commit.sha.slice(0, 8)} {commit.subject}
                </li>
              ))}
            </ul>
            <h4>Diff against develop</h4>
            <pre className="maint-diff">{source.diff || "No diff yet."}</pre>
          </>
        )}
      </Dialog>

      <Dialog title="Stack scan" open={panel === "stack"} onClose={() => setPanel(null)}>
        <p>Languages: {(detail?.scan?.languages ?? []).join(", ") || "none detected"}</p>
        <p>Detected profiles: {(detail?.scan?.profiles ?? []).join(", ") || "none"}</p>
        {(detail?.scan?.unknown ?? []).length > 0 && <p className="muted">Also found: {(detail?.scan?.unknown ?? []).join(", ")}</p>}
      </Dialog>

      <Dialog title="Confirm profiles" open={panel === "profiles"} onClose={() => setPanel(null)}>
        {error && <p className="error">{error}</p>}
        <p>Confirm the profiles AppForge can work with.</p>
        <div className="maint-form">
          {["web-next", "rest-fastapi", "mobile-flutter"].map((key) => (
            <label key={key}>
              <input type="checkbox" checked={profiles.includes(key)} onChange={() => toggleProfile(key)} /> {key}
            </label>
          ))}
          <button
            type="button"
            disabled={busy || profiles.length === 0}
            onClick={() =>
              void run(async () => {
                await apiPost(`/projects/${params.id}/profiles/confirm`, { profiles });
                setPanel(null);
              })
            }
          >
            Confirm profiles
          </button>
        </div>
      </Dialog>

      <Dialog title="Where should this ZIP live?" open={panel === "storage"} onClose={() => setPanel(null)}>
        {error && <p className="error">{error}</p>}
        <p>Keep a local git repository, or create a new private GitHub repository.</p>
        <div className="dialog-actions">
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await apiPost(`/projects/${params.id}/storage`, { destination: "local" });
                setPanel(null);
              })
            }
          >
            Keep local git
          </button>
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await apiPost(`/projects/${params.id}/storage`, { destination: "github" });
                setPanel(null);
              })
            }
          >
            Create private GitHub repo
          </button>
        </div>
      </Dialog>
    </div>
  );
}
