export function matchesAgentQuery(agent, query) {
  const needle = String(query ?? "")
    .trim()
    .toLowerCase();
  if (!needle) return true;
  const haystack = [agent?.key, agent?.role, agent?.model_class, agent?.status]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return haystack.includes(needle);
}

export function matchesAgentTab(status, tab) {
  if (tab === "active") return status === "active";
  if (tab === "disabled") return status === "disabled";
  return true;
}

export function formatAgentScore(score, field) {
  if (!score) return "—";
  if (field === "avg_cost_eur") return `€${Number(score.avg_cost_eur ?? 0).toFixed(4)}`;
  const rate = Number(score[field] ?? 0);
  return `${Math.round(rate * 100)}%`;
}

export function agentSuccessPercent(score) {
  if (!score) return 0;
  return Math.max(0, Math.min(100, Math.round(Number(score.success_rate ?? 0) * 100)));
}
