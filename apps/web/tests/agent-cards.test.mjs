import assert from "node:assert/strict";
import test from "node:test";
import {
  agentSuccessPercent,
  formatAgentScore,
  matchesAgentQuery,
  matchesAgentTab,
} from "../lib/agent-cards.mjs";

test("agent cards filter real registry rows and format P6 scores", () => {
  const analyst = { key: "analyst", role: "Business Analyst", model_class: "planner", status: "active" };
  const dataBi = { key: "data_bi", role: "Data / BI", model_class: "planner", status: "disabled" };
  assert.equal(matchesAgentQuery(analyst, ""), true);
  assert.equal(matchesAgentQuery(analyst, "business"), true);
  assert.equal(matchesAgentQuery(analyst, "coder"), false);
  assert.equal(matchesAgentTab("active", "all"), true);
  assert.equal(matchesAgentTab("disabled", "active"), false);
  assert.equal(matchesAgentTab(dataBi.status, "disabled"), true);
  assert.equal(formatAgentScore(undefined, "success_rate"), "—");
  assert.equal(formatAgentScore({ success_rate: 0.667, first_pass_rate: 0, avg_cost_eur: 0.5494 }, "success_rate"), "67%");
  assert.equal(formatAgentScore({ success_rate: 1, first_pass_rate: 1, avg_cost_eur: 0.0664 }, "avg_cost_eur"), "€0.0664");
  assert.equal(agentSuccessPercent({ success_rate: 1 }), 100);
  assert.equal(agentSuccessPercent(undefined), 0);
});
