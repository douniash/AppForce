"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { apiGet, apiPost, apiPut } from "@/lib/api";

type Node = {
  key: string;
  agent_key: string;
  title: string;
  depends_on: string[];
  ownership_globs: string[];
};

type Template = {
  key: string;
  name: string;
  builtin: boolean;
  definition: { nodes?: Node[]; gates?: unknown[] };
};

export default function WorkflowsPage() {
  const [rows, setRows] = useState<Template[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [cloneKey, setCloneKey] = useState("");
  const [cloneName, setCloneName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const items = await apiGet<Template[]>("/workflows");
    setRows(items);
    setSelected((current) => current || items[0]?.key || "");
  }, []);

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load workflows"));
  }, [load]);

  const current = rows.find((row) => row.key === selected) ?? null;
  const nodes = current?.definition.nodes ?? [];
  const layers = useMemo(() => groupNodes(nodes), [nodes]);

  async function onClone(event: FormEvent) {
    event.preventDefault();
    if (!current) return;
    setBusy(true);
    setError(null);
    try {
      const created = await apiPost<Template>("/workflows/clone", {
        source_key: current.key,
        key: cloneKey,
        name: cloneName,
      });
      setCloneKey("");
      setCloneName("");
      await load();
      setSelected(created.key);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Clone failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveNode(index: number, patch: Partial<Node>) {
    if (!current || current.builtin) return;
    const nextNodes = nodes.map((node, nodeIndex) => (nodeIndex === index ? { ...node, ...patch } : node));
    setBusy(true);
    try {
      await apiPut(`/workflows/${current.key}`, {
        name: current.name,
        definition: { ...current.definition, nodes: nextNodes },
      });
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h2>Workflows</h2>
      <p className="muted">
        Built-in templates stay read-only because startup restores them. Clone one to edit the cards. Factory start still
        uses the project default template unless a run is started with another key.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="factory-task-row">
        {rows.map((row) => (
          <button
            key={row.key}
            type="button"
            className={row.key === selected ? "" : "secondary"}
            onClick={() => setSelected(row.key)}
          >
            {row.name}
          </button>
        ))}
      </div>
      {current && (
        <section className="card">
          <div className="factory-task-row">
            <strong>{current.name}</strong>
            <span className="chip chip-soft">{current.key}</span>
            {current.builtin && <span className="pill pill-warn">Read-only</span>}
          </div>
          <div className="workflow-canvas">
            {layers.map((layer, layerIndex) => (
              <div key={layerIndex} className="workflow-layer">
                {layer.map((node) => {
                  const index = nodes.findIndex((item) => item.key === node.key);
                  return (
                    <article key={node.key} className="workflow-node">
                      <p className="studio-eyebrow">{node.agent_key}</p>
                      {current.builtin ? (
                        <strong>{node.title}</strong>
                      ) : (
                        <input
                          defaultValue={node.title}
                          disabled={busy}
                          onBlur={(event) => {
                            if (event.target.value !== node.title) void saveNode(index, { title: event.target.value });
                          }}
                        />
                      )}
                      <p className="muted">{node.depends_on.length ? `After ${node.depends_on.join(", ")}` : "Starts first"}</p>
                    </article>
                  );
                })}
              </div>
            ))}
          </div>
          <form className="factory-task-row" onSubmit={(event) => void onClone(event)}>
            <input value={cloneKey} onChange={(event) => setCloneKey(event.target.value)} placeholder="new_key" required />
            <input value={cloneName} onChange={(event) => setCloneName(event.target.value)} placeholder="Clone name" required />
            <button type="submit" disabled={busy}>
              Clone to edit
            </button>
          </form>
        </section>
      )}
    </>
  );
}

function groupNodes(nodes: Node[]): Node[][] {
  const remaining = [...nodes];
  const placed = new Set<string>();
  const layers: Node[][] = [];
  while (remaining.length) {
    const layer = remaining.filter((node) => (node.depends_on || []).every((dep) => placed.has(dep)));
    if (layer.length === 0) {
      layers.push(remaining.splice(0));
      break;
    }
    for (const node of layer) {
      placed.add(node.key);
      remaining.splice(remaining.indexOf(node), 1);
    }
    layers.push(layer);
  }
  return layers;
}
