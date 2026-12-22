import { apiGet } from "@/lib/api-server";
import { AgentsClient, type Agent, type Score } from "../../agents/agents-client";

export default async function SettingsAgentsPage() {
  let agents: Agent[] = [];
  let scores: Score[] = [];
  let error: string | null = null;
  try {
    [agents, scores] = await Promise.all([
      apiGet<Agent[]>("/agents"),
      apiGet<Score[]>("/agents/scores"),
    ]);
  } catch (e) {
    error = e instanceof Error ? e.message : "API error";
  }

  return <AgentsClient agents={agents} scores={scores} error={error} />;
}
