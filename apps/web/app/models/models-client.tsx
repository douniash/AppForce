"use client";

import { useState } from "react";
import { apiPost, apiPut } from "@/lib/api";

export function ModelsClient({ anthropicSet }: { anthropicSet: boolean }) {
  const [key, setKey] = useState("");
  const [ping, setPing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [leftModel, setLeftModel] = useState("claude-sonnet-5-5");
  const [rightModel, setRightModel] = useState("claude-haiku-5-5");
  const [benchmark, setBenchmark] = useState<string | null>(null);

  async function saveKey(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiPut("/secrets/anthropic_api_key", { value: key });
      setKey("");
      setPing("Key saved. Run Ping below.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function runPing() {
    setError(null);
    setPing(null);
    try {
      const result = await apiPost<{ reply: string; model: string }>("/models/ping");
      setPing(`${result.model}: ${result.reply}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ping failed");
    }
  }

  async function runBenchmark() {
    setError(null);
    setBenchmark(null);
    try {
      const result = await apiPost<{
        status: string;
        cost_eur: number;
        models: { model: string; passed: boolean; cost_eur: number }[];
      }>("/evals/benchmark", { models: [leftModel, rightModel] });
      const lines = result.models
        .map((row) => `${row.model}: ${row.passed ? "passed" : "failed"} · €${row.cost_eur.toFixed(4)}`)
        .join(" · ");
      setBenchmark(`${result.status}. ${lines}. Default model unchanged.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark failed");
    }
  }

  return (
    <div className="card">
      <h3>Ping (Haiku)</h3>
      {!anthropicSet && (
        <form onSubmit={saveKey}>
          <div className="field">
            <label htmlFor="anthropic">Anthropic API key</label>
            <input
              id="anthropic"
              type="password"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              autoComplete="off"
              placeholder="sk-ant-…"
            />
          </div>
          <button type="submit" disabled={saving || !key}>
            Save key
          </button>
        </form>
      )}
      <p style={{ marginTop: "1rem" }}>
        <button type="button" className="secondary" onClick={() => void runPing()}>
          Ping provider
        </button>
      </p>
      {ping && <p className="ok">{ping}</p>}
      <h3>Two-model benchmark</h3>
      <p className="muted">Runs the same small eval on two models. It does not change the default model.</p>
      <div className="field">
        <label htmlFor="bench-left">First model</label>
        <input id="bench-left" value={leftModel} onChange={(e) => setLeftModel(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="bench-right">Second model</label>
        <input id="bench-right" value={rightModel} onChange={(e) => setRightModel(e.target.value)} />
      </div>
      <p>
        <button type="button" className="secondary" onClick={() => void runBenchmark()}>
          Run benchmark
        </button>
      </p>
      {benchmark && <p className="ok">{benchmark}</p>}
      {error && <p className="error">{error}</p>}
    </div>
  );
}