import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const css = readFileSync(join(root, "app", "globals.css"), "utf8");
const workspace = readFileSync(join(root, "app", "projects", "[id]", "project-workspace.tsx"), "utf8");
const studio = readFileSync(join(root, "app", "projects", "[id]", "requirements-studio.tsx"), "utf8");
const projectList = readFileSync(join(root, "app", "projects", "project-list.tsx"), "utf8");
const factoryRun = readFileSync(join(root, "app", "projects", "[id]", "factory-run.tsx"), "utf8");
const agentsPage = readFileSync(join(root, "app", "agents", "page.tsx"), "utf8");
const agentsClient = readFileSync(join(root, "app", "agents", "agents-client.tsx"), "utf8");
const modelsClient = readFileSync(join(root, "app", "models", "models-client.tsx"), "utf8");
const repositoryPanel = readFileSync(join(root, "app", "projects", "[id]", "repository-panel.tsx"), "utf8");

test("project workspace lays panels out in three even columns", () => {
  assert.match(css, /\.project-workspace\s*\{[^}]*grid-template-columns:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)/s);
  assert.match(css, /\.project-workspace\s*>\s*\.studio-hero\s*\{[^}]*grid-column:\s*1\s*\/\s*-1/s);
});

test("project workspace keeps factory, cost, and requirements as the three panels", () => {
  assert.match(workspace, /<FactoryRun/);
  assert.match(workspace, /<CostPanel/);
  assert.match(workspace, /<RequirementsStudio/);
  assert.match(studio, /className="studio-shell studio-body"/);
  assert.match(studio, /\{children\}/);
});

test("project page shows a live activity indicator", () => {
  assert.match(studio, /<ProjectActivity/);
  assert.match(css, /\.activity-dot\.is-live/);
  assert.match(css, /@keyframes pulse-dot/);
});

test("new projects select Flutter Android", () => {
  assert.match(projectList, /mobile-flutter/);
  assert.match(projectList, /mobile_target: mobile \? "android" : null/);
  assert.doesNotMatch(projectList, /option value="windows"/);
  assert.doesNotMatch(projectList, /profiles\.push\("mobile-maui"\)/);
});

test("existing repositories can be connected and scanned", () => {
  assert.match(projectList, /existing_repo/);
  assert.match(projectList, /maintenance/);
  assert.match(workspace, /<RepositoryPanel/);
  assert.match(repositoryPanel, /Connect existing repository/);
  assert.match(repositoryPanel, /Scan repository/);
  assert.match(css, /\.project-workspace\s*>\s*\.repository-panel/);
});

test("agents page shows scores and models page can run a benchmark", () => {
  assert.match(agentsPage, /\/agents\/scores/);
  assert.match(agentsClient, /First pass/);
  assert.match(agentsClient, /Avg cost/);
  assert.match(agentsClient, /agent-card-grid/);
  assert.match(css, /\.agent-card-grid/);
  assert.match(modelsClient, /\/evals\/benchmark/);
  assert.match(modelsClient, /Run benchmark/);
});

test("factory panel names the Flutter Android sandbox", () => {
  assert.match(factoryRun, /Flutter Android/);
});

test("factory panel can migrate a MAUI project to Flutter", () => {
  assert.match(factoryRun, /Migrate to Flutter/);
  assert.match(factoryRun, /\/migrate-mobile/);
});

test("factory panel can start a localhost preview and show CI and scan status", () => {
  assert.match(factoryRun, /Start preview/);
  assert.match(factoryRun, /\/preview/);
  assert.match(factoryRun, /127\.0\.0\.1/);
  assert.match(factoryRun, /Run security scan/);
  assert.match(factoryRun, /\/security-scan/);
  assert.match(factoryRun, /\/ci/);
  assert.match(factoryRun, /Refresh CI/);
  assert.match(factoryRun, /\/ci\/refresh/);
});

test("cost panel shows the P5 cost types", () => {
  const costPanel = readFileSync(join(root, "app", "projects", "[id]", "cost-panel.tsx"), "utf8");
  assert.match(costPanel, /AI estimate/);
  assert.match(costPanel, /Actual AI/);
  assert.match(costPanel, /Infrastructure/);
  assert.match(costPanel, /Storage/);
  assert.match(costPanel, /External APIs/);
  assert.match(costPanel, /Reserved for tasks that have not finished yet/);
  assert.match(costPanel, /Model charges already recorded/);
  assert.match(costPanel, /Stays at zero until invoices exist/);
});

test("notifications and dashboard show the Today summary", () => {
  const notifications = readFileSync(join(root, "app", "notifications", "page.tsx"), "utf8");
  const dashboard = readFileSync(join(root, "app", "page.tsx"), "utf8");
  assert.match(notifications, /<h3>Today<\/h3>/);
  assert.match(notifications, /\/notifications\/summary/);
  assert.match(dashboard, /<h3>Today<\/h3>/);
  assert.match(dashboard, /\/notifications\/summary/);
});

test("projects can be deleted from the list and the project page", () => {
  const deleteHelper = readFileSync(join(root, "app", "projects", "delete-project.tsx"), "utf8");
  const api = readFileSync(join(root, "lib", "api.ts"), "utf8");
  assert.match(projectList, /Delete/);
  assert.match(projectList, /confirmDeleteProject/);
  assert.match(studio, /Delete/);
  assert.match(studio, /confirmDeleteProject/);
  assert.match(deleteHelper, /Type the project name to confirm/);
  assert.match(api, /export async function apiDelete/);
  assert.match(css, /\.project-delete/);
});
