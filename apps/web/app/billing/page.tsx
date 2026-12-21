"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

type Line = { description: string; amount_eur: number };
type Usage = { period: string; amount_eur: number; lines: Line[]; plan: string };
type Invoice = { id: string; period: string; status: string; amount_eur: number; lines: Line[] };
type Billing = { usage: Usage; invoices: Invoice[] };

export default function BillingPage() {
  const [data, setData] = useState<Billing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setData(await apiGet<Billing>("/billing"));
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load billing"));
  }, [load]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      await apiPost("/billing/invoices", {});
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create invoice");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h2>Billing</h2>
      <p className="muted">
        Local plan. Amounts come from recorded AI usage in EUR. There is no payment processor. Marking an invoice paid is
        bookkeeping only.
      </p>
      {error && <p className="error">{error}</p>}
      {data && (
        <section className="card">
          <p className="studio-eyebrow">{data.usage.plan} plan</p>
          <h3>
            {data.usage.period}: €{data.usage.amount_eur.toFixed(4)}
          </h3>
          {data.usage.lines.length === 0 && <p className="muted">No recorded AI usage this month.</p>}
          <ul>
            {data.usage.lines.map((line) => (
              <li key={line.description}>
                {line.description}: €{line.amount_eur.toFixed(4)}
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => void generate()} disabled={busy}>
            Generate invoice
          </button>
        </section>
      )}
      {data?.invoices.map((invoice) => (
        <section key={invoice.id} className="card">
          <div className="factory-task-row">
            <strong>{invoice.period}</strong>
            <span className="chip chip-soft">{invoice.status}</span>
            <span>€{invoice.amount_eur.toFixed(4)}</span>
          </div>
          <ul>
            {invoice.lines.map((line) => (
              <li key={line.description}>
                {line.description}: €{line.amount_eur.toFixed(4)}
              </li>
            ))}
          </ul>
          <div className="factory-task-row">
            {invoice.status === "draft" && (
              <button type="button" onClick={() => void apiPost(`/billing/invoices/${invoice.id}/issue`, {}).then(load)}>
                Issue
              </button>
            )}
            {invoice.status !== "paid" && (
              <button
                type="button"
                className="secondary"
                onClick={() => void apiPost(`/billing/invoices/${invoice.id}/paid`, {}).then(load)}
              >
                Mark paid
              </button>
            )}
          </div>
        </section>
      ))}
    </>
  );
}
