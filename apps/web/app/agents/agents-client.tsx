"use client";

import { useMemo, useState } from "react";
import {
  agentSuccessPercent,
  formatAgentScore,
  matchesAgentQuery,
  matchesAgentTab,
} from "@/lib/agent-cards.mjs";

export type Agent = {
  key: string;
  role: string;
  model_class: string;
  allowed_profiles: string[];
  allowed_tools: string[];
  status: string;
  max_cost_eur_per_task: number;
  max_runtime_minutes: number;
  max_retries: number;
  write_paths_policy: string;
  prompt_version: number | null;
};

export type Score = {
  agent_key: string;
  tasks: number;
  success_rate: number;
  first_pass_rate: number;
  avg_cost_eur: number;
};

const TABS = [
  { id: "all", label: "All agents" },
  { id: "active", label: "Active" },
  { id: "disabled", label: "Disabled" },
] as const;

function AgentIcon({ agent }: { agent: Agent }) {
  if (agent.key === "qa") {
    return (
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M9 11.5 11 13.5 15.5 9" />
        <rect x="4" y="4" width="16" height="16" rx="3" />
      </svg>
    );
  }
  if (agent.key === "reviewer") {
    return (
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8">
        <circle cx="11" cy="11" r="6" />
        <path d="m20 20-3.5-3.5" />
      </svg>
    );
  }
  if (agent.model_class === "coder") {
    return (
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="m8 8-4 4 4 4" />
        <path d="m16 8 4 4-4 4" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 3.5 13.8 9H20l-5 3.6 1.9 5.9L12 15.8 7.1 18.5 9 12.6 4 9h6.2L12 3.5Z" />
    </svg>
  );
}

export function AgentsClient({
  agents,
  scores,
  error,
}: {
  agents: Agent[];
  scores: Score[];
  error: string | null;
}) {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [classFilter, setClassFilter] = useState("all");
  const [view, setView] = useState<"grid" | "list">("grid");
  const [query, setQuery] = useState("");
  const [openKey, setOpenKey] = useState<string | null>(null);

  const scoreByKey = useMemo(
    () => Object.fromEntries(scores.map((row) => [row.agent_key, row])),
    [scores],
  );
  const statuses = useMemo(
    () => [...new Set(agents.map((agent) => agent.status))].sort(),
    [agents],
  );
  const modelClasses = useMemo(
    () => [...new Set(agents.map((agent) => agent.model_class))].sort(),
    [agents],
  );

  const visibleAgents = useMemo(
    () =>
      agents.filter(
        (agent) =>
          matchesAgentQuery(agent, query) &&
          matchesAgentTab(agent.status, tab) &&
          (statusFilter === "all" || agent.status === statusFilter) &&
          (classFilter === "all" || agent.model_class === classFilter),
      ),
    [agents, query, tab, statusFilter, classFilter],
  );

  return (
    <div className="agents-page">
      <header className="projects-head">
        <div>
          <h2>AI Agents</h2>
          <p className="muted">Agent Registry. Definitions, limits, and scores from finished tasks.</p>
        </div>
      </header>

      {error && <p className="error">{error}</p>}

      <div className="projects-toolbar agents-toolbar">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search agents..."
          aria-label="Search agents on this page"
        />
        <select
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          aria-label="All statuses"
        >
          <option value="all">All statuses</option>
          {statuses.map((status) => (
            <option key={status} value={status}>
              {status}
            </option>
          ))}
        </select>
        <select
          value={classFilter}
          onChange={(event) => setClassFilter(event.target.value)}
          aria-label="All model classes"
        >
          <option value="all">All model classes</option>
          {modelClasses.map((modelClass) => (
            <option key={modelClass} value={modelClass}>
              {modelClass}
            </option>
          ))}
        </select>
        <div className="projects-view-toggle" role="group" aria-label="Agent view">
          <button
            type="button"
            className={view === "grid" ? "active" : undefined}
            onClick={() => setView("grid")}
            aria-pressed={view === "grid"}
          >
            Grid
          </button>
          <button
            type="button"
            className={view === "list" ? "active" : undefined}
            onClick={() => setView("list")}
            aria-pressed={view === "list"}
          >
            List
          </button>
        </div>
      </div>

      <div className="projects-tabs" role="tablist">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={tab === item.id ? "active" : undefined}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {agents.length === 0 && !error ? (
        <p className="muted">No agents in the registry.</p>
      ) : visibleAgents.length === 0 ? (
        <p className="muted">No agents match this search.</p>
      ) : view === "grid" ? (
        <div className="agent-card-grid">
          {visibleAgents.map((agent) => {
            const score = scoreByKey[agent.key];
            const success = agentSuccessPercent(score);
            const detailsOpen = openKey === agent.key;
            return (
              <article key={agent.key} className="agent-card">
                <div className="project-card-top">
                  <span className="project-card-icon" aria-hidden>
                    <AgentIcon agent={agent} />
                  </span>
                  <div>
                    <strong>{agent.role}</strong>
                    <p className="muted">
                      {agent.model_class} · {agent.key}
                    </p>
                  </div>
                  <div className="agent-card-actions">
                    <span className={`project-status status-${agent.status}`}>{agent.status}</span>
                    <button
                      type="button"
                      className="agent-card-menu"
                      aria-expanded={detailsOpen}
                      aria-label={`Details for ${agent.role}`}
                      onClick={() => setOpenKey(detailsOpen ? null : agent.key)}
                    >
                      ···
                    </button>
                  </div>
                </div>
                <p className="project-card-copy muted">
                  Limit €{agent.max_cost_eur_per_task} / {agent.max_runtime_minutes}m · Prompt v
                  {agent.prompt_version ?? "—"} · {agent.max_retries} retries
                </p>
                <div className="project-card-progress">
                  <div className="project-progress-track">
                    <span style={{ width: `${success}%` }} />
                  </div>
                  <span>{score ? `${success}%` : "—"}</span>
                </div>
                <p className="agent-card-scores">
                  Success {formatAgentScore(score, "success_rate")} · First pass{" "}
                  {formatAgentScore(score, "first_pass_rate")} · Avg cost{" "}
                  {formatAgentScore(score, "avg_cost_eur")}
                </p>
                <div className="project-card-meta muted">
                  <span>Prompt v{agent.prompt_version ?? "—"}</span>
                  <span>
                    {score?.tasks ?? 0} finished task{(score?.tasks ?? 0) === 1 ? "" : "s"}
                  </span>
                </div>
                {detailsOpen ? (
                  <dl className="agent-card-details">
                    <div>
                      <dt>Key</dt>
                      <dd>{agent.key}</dd>
                    </div>
                    <div>
                      <dt>Profiles</dt>
                      <dd>{agent.allowed_profiles.length ? agent.allowed_profiles.join(", ") : "—"}</dd>
                    </div>
                    <div>
                      <dt>Tools</dt>
                      <dd>{agent.allowed_tools.length ? agent.allowed_tools.join(", ") : "—"}</dd>
                    </div>
                    <div>
                      <dt>Write policy</dt>
                      <dd>{agent.write_paths_policy}</dd>
                    </div>
                  </dl>
                ) : null}
              </article>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Key</th>
                <th>Role</th>
                <th>Model class</th>
                <th>Limits</th>
                <th>Prompt v</th>
                <th>Status</th>
                <th>Success</th>
                <th>First pass</th>
                <th>Avg cost</th>
              </tr>
            </thead>
            <tbody>
              {visibleAgents.map((agent) => {
                const score = scoreByKey[agent.key];
                return (
                  <tr key={agent.key}>
                    <td>{agent.key}</td>
                    <td>{agent.role}</td>
                    <td>{agent.model_class}</td>
                    <td>
                      €{agent.max_cost_eur_per_task} / {agent.max_runtime_minutes}m
                    </td>
                    <td>{agent.prompt_version ?? "—"}</td>
                    <td>
                      <span className={agent.status === "active" ? "pill ok" : "pill bad"}>
                        {agent.status}
                      </span>
                    </td>
                    <td>{formatAgentScore(score, "success_rate")}</td>
                    <td>{formatAgentScore(score, "first_pass_rate")}</td>
                    <td>{formatAgentScore(score, "avg_cost_eur")}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">Scores come from finished tasks. They do not change agent permissions.</p>
    </div>
  );
}
