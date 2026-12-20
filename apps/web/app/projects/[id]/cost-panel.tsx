"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiGet, apiPatch } from "@/lib/api";
import { formatCostDual } from "@/lib/format-cost";

type Cost = {
  budget_eur: number;
  reserved_eur: number;
  actual_eur: number;
  remaining_eur: number;
  percent_of_budget: number;
  limit_state: string;
  estimate_ai_eur: number;
  actual_ai_eur: number;
  infrastructure_eur: number;
  storage_eur: number;
  external_api_eur: number;
  by_agent: { agent_key: string; cost_eur: number; calls: number }[];
  by_model: { model: string; cost_eur: number; calls: number }[];
  recent: {
    id: string;
    model: string;
    agent_key: string | null;
    input_tokens: number;
    output_tokens: number;
    cache_read_tokens: number;
    cache_write_tokens: number;
    cost_eur: number;
  }[];
};

const LIMIT_LABEL: Record<string, string> = {
  ok: "Within budget",
  notice: "50% of budget used",
  approaching: "Approaching limit",
  exceeded: "Limit exceeded",
};

export function CostPanel({ projectId }: { projectId: string }) {
  const [cost, setCost] = useState<Cost | null>(null);
  const [budget, setBudget] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const row = await apiGet<Cost>(`/projects/${projectId}/cost`);
    setCost(row);
    setBudget(String(row.budget_eur));
  }, [projectId]);

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : "Cost load failed"));
  }, [load]);

  async function saveBudget(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPatch(`/projects/${projectId}/budget`, { budget_eur: Number(budget) });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Budget update failed");
    } finally {
      setBusy(false);
    }
  }

  if (!cost) {
    return (
      <section className="card elevated">
        <h2 className="section-title">Cost</h2>
        {error ? <p className="error">{error}</p> : <p className="muted">Loading cost…</p>}
      </section>
    );
  }

  return (
    <section className="card elevated cost-panel">
      <header className="factory-head">
        <div>
          <p className="studio-eyebrow">Budget</p>
          <h2 className="section-title">Cost</h2>
        </div>
        <span className={`chip ${cost.limit_state === "ok" ? "chip-soft" : "chip-alert"}`}>
          {LIMIT_LABEL[cost.limit_state] ?? cost.limit_state}
        </span>
      </header>

      <div className="cost-metrics">
        <div>
          <span className="muted">Budget</span>
          <strong>{formatCostDual(cost.budget_eur)}</strong>
        </div>
        <div>
          <span className="muted">Reserved</span>
          <strong>{formatCostDual(cost.reserved_eur)}</strong>
        </div>
        <div>
          <span className="muted">Actual</span>
          <strong>{formatCostDual(cost.actual_eur)}</strong>
        </div>
        <div>
          <span className="muted">Remaining</span>
          <strong>{formatCostDual(cost.remaining_eur)}</strong>
        </div>
        <div>
          <span className="muted">Used</span>
          <strong>{cost.percent_of_budget}%</strong>
        </div>
      </div>

      <h3>Cost types</h3>
      <div className="cost-metrics">
        <div>
          <span className="muted">AI estimate</span>
          <strong>{formatCostDual(cost.estimate_ai_eur)}</strong>
          <span className="cost-type-help">Reserved for tasks that have not finished yet.</span>
        </div>
        <div>
          <span className="muted">Actual AI</span>
          <strong>{formatCostDual(cost.actual_ai_eur)}</strong>
          <span className="cost-type-help">Model charges already recorded for this project.</span>
        </div>
        <div>
          <span className="muted">Infrastructure</span>
          <strong>{formatCostDual(cost.infrastructure_eur)}</strong>
          <span className="cost-type-help">Compute and hosting. Stays at zero until invoices exist.</span>
        </div>
        <div>
          <span className="muted">Storage</span>
          <strong>{formatCostDual(cost.storage_eur)}</strong>
          <span className="cost-type-help">Disk and stored artifacts. Stays at zero until invoices exist.</span>
        </div>
        <div>
          <span className="muted">External APIs</span>
          <strong>{formatCostDual(cost.external_api_eur)}</strong>
          <span className="cost-type-help">Paid third-party APIs. Stays at zero until invoices exist.</span>
        </div>
      </div>

      <form className="cost-budget-form" onSubmit={(event) => void saveBudget(event)}>
        <label>
          Budget (EUR)
          <input
            type="number"
            min={0.01}
            step={0.01}
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
          />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Update budget"}
        </button>
      </form>
      {error && <p className="error">{error}</p>}

      <h3>By agent</h3>
      <table>
        <thead>
          <tr>
            <th>Agent</th>
            <th>Calls</th>
            <th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {cost.by_agent.map((row) => (
            <tr key={row.agent_key}>
              <td>{row.agent_key}</td>
              <td>{row.calls}</td>
              <td>{formatCostDual(row.cost_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>By model</h3>
      <table>
        <thead>
          <tr>
            <th>Model</th>
            <th>Calls</th>
            <th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {cost.by_model.map((row) => (
            <tr key={row.model}>
              <td>{row.model}</td>
              <td>{row.calls}</td>
              <td>{formatCostDual(row.cost_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Recent calls</h3>
      <table>
        <thead>
          <tr>
            <th>Agent</th>
            <th>Model</th>
            <th>Tokens</th>
            <th>Cache</th>
            <th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {cost.recent.map((row) => (
            <tr key={row.id}>
              <td>{row.agent_key ?? "—"}</td>
              <td>{row.model}</td>
              <td>
                {row.input_tokens} / {row.output_tokens}
              </td>
              <td>
                {row.cache_read_tokens} / {row.cache_write_tokens}
              </td>
              <td>{formatCostDual(row.cost_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
