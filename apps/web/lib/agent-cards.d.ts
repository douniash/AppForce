export function matchesAgentQuery(
  agent: { key?: string; role?: string; model_class?: string; status?: string },
  query: string,
): boolean;
export function matchesAgentTab(status: string, tab: string): boolean;
export function formatAgentScore(
  score: { success_rate?: number; first_pass_rate?: number; avg_cost_eur?: number } | undefined,
  field: "success_rate" | "first_pass_rate" | "avg_cost_eur",
): string;
export function agentSuccessPercent(
  score: { success_rate?: number } | undefined,
): number;
