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
const agentsPage = readFileSync(join(root, "app", "settings", "agents", "page.tsx"), "utf8");
const agentsClient = readFileSync(join(root, "app", "agents", "agents-client.tsx"), "utf8");
const modelsClient = readFileSync(join(root, "app", "models", "models-client.tsx"), "utf8");
const repositoryPanel = readFileSync(join(root, "app", "projects", "[id]", "repository-panel.tsx"), "utf8");

test("project workspace keeps one project screen with status, agent, and open work", () => {
  const overview = readFileSync(join(root, "app", "projects", "[id]", "project-overview.tsx"), "utf8");
  assert.match(workspace, /<ProjectOverview/);
  assert.match(workspace, /<FactoryRun/);
  assert.match(workspace, /<CostPanel/);
  assert.match(workspace, /<RequirementsStudio/);
  assert.match(workspace, /<MaintenancePanel/);
  assert.match(overview, /Agent now/);
  assert.match(overview, /Open work/);
  assert.match(overview, /FlowSteps/);
  assert.match(workspace, /project-body/);
  assert.match(workspace, /aria-orientation="vertical"/);
  assert.match(css, /\.project-body\s*\{[^}]*grid-template-columns:\s*200px/s);
  assert.match(css, /\.project-tabs\s*\{[^}]*flex-direction:\s*column/s);
  assert.match(css, /\.project-glance/);
  assert.match(studio, /className="studio-shell studio-body"/);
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
  assert.match(repositoryPanel, /Loading repository/);
  assert.match(repositoryPanel, /Reading the files and commits/);
  assert.match(repositoryPanel, /Loading file/);
  assert.match(repositoryPanel, /repository-spinner/);
  assert.match(css, /\.repository-spinner/);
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

test("every page can show help and the topbar has a Help button", () => {
  const topbar = readFileSync(join(root, "components", "Topbar.tsx"), "utf8");
  const shell = readFileSync(join(root, "components", "AppShell.tsx"), "utf8");
  const help = readFileSync(join(root, "lib", "page-help.ts"), "utf8");
  const login = readFileSync(join(root, "app", "login", "page.tsx"), "utf8");
  const provider = readFileSync(join(root, "components", "HelpProvider.tsx"), "utf8");
  assert.match(topbar, /aria-label="Help"/);
  assert.match(topbar, />\s*\?\s*</);
  assert.match(provider, /useState\(false\)/);
  assert.match(login, /useState\(false\)/);
  assert.match(login, /aria-label="Help"/);
  assert.match(topbar, /topbar-help/);
  assert.match(shell, /PageHelp/);
  assert.match(help, /What this page is for|purpose:/);
  assert.match(help, /\/billing/);
  assert.match(help, /\/vault/);
  assert.match(help, /\/workflows/);
  assert.match(login, /helpFor\("\/login"\)/);
  assert.match(css, /\.page-help/);
  assert.match(css, /\.topbar-help/);
});

test("login protects the workspace and settings can change the password", () => {
  const login = readFileSync(join(root, "app", "login", "page.tsx"), "utf8");
  const settings = readFileSync(join(root, "app", "settings", "page.tsx"), "utf8");
  const account = readFileSync(join(root, "app", "account", "page.tsx"), "utf8");
  const topbarAccount = readFileSync(join(root, "components", "Topbar.tsx"), "utf8");
  const passwordForm = readFileSync(join(root, "app", "settings", "password-form.tsx"), "utf8");
  const api = readFileSync(join(root, "lib", "api.ts"), "utf8");
  const middleware = readFileSync(join(root, "middleware.ts"), "utf8");
  const twoFactorForm = readFileSync(join(root, "app", "settings", "two-factor-form.tsx"), "utf8");
  assert.match(login, /\/auth\/setup/);
  assert.match(login, /\/auth\/login/);
  assert.match(login, /\/auth\/2fa\/verify/);
  assert.match(login, /Set owner password/);
  assert.match(login, /Two-factor code/);
  assert.match(settings, /Platform status/);
  assert.match(settings, /Owner email/);
  assert.match(settings, /Database/);
  assert.match(settings, /Docker/);
  assert.match(settings, /GitHub CLI/);
  assert.doesNotMatch(settings, /PasswordForm/);
  assert.doesNotMatch(settings, /TwoFactorForm/);
  assert.match(account, /PasswordForm/);
  assert.match(account, /TwoFactorForm/);
  assert.match(topbarAccount, /Account settings/);
  assert.match(topbarAccount, /aria-haspopup="menu"/);
  const apiTokens = readFileSync(join(root, "app", "settings", "api-tokens-form.tsx"), "utf8");
  assert.match(settings, /ApiTokensForm/);
  assert.match(apiTokens, /\/api-tokens/);
  assert.match(apiTokens, /\/v1\/projects/);
  assert.match(apiTokens, /Authorization: Bearer/);
  assert.match(passwordForm, /\/auth\/password/);
  assert.match(twoFactorForm, /\/auth\/2fa\/setup/);
  assert.match(twoFactorForm, /\/auth\/2fa\/enable/);
  assert.match(twoFactorForm, /recovery_codes/);
  assert.match(twoFactorForm, /QRCode\.toDataURL/);
  assert.match(twoFactorForm, /Google Authenticator/);
  assert.match(twoFactorForm, /Microsoft Authenticator/);
  assert.match(css, /\.totp-qr/);
  assert.match(api, /credentials: "include"/);
  assert.match(api, /\/api-proxy/);
  assert.match(middleware, /appforge_session/);
  assert.match(css, /\.auth-screen/);
});

test("remaining P8 screens cover channels, billing, marketplace, workflows, and vault", () => {
  const notifications = readFileSync(join(root, "app", "notifications", "page.tsx"), "utf8");
  const channels = readFileSync(join(root, "app", "notifications", "channels-form.tsx"), "utf8");
  const billing = readFileSync(join(root, "app", "billing", "page.tsx"), "utf8");
  const marketplace = readFileSync(join(root, "app", "marketplace", "page.tsx"), "utf8");
  const workflows = readFileSync(join(root, "app", "settings", "workflows", "page.tsx"), "utf8");
  const vault = readFileSync(join(root, "app", "vault", "page.tsx"), "utf8");
  assert.match(notifications, /ChannelsForm/);
  assert.match(notifications, /notification-split/);
  assert.match(notifications, /Mark read/);
  assert.match(notifications, /Investigate/);
  assert.match(notifications, /Notification agent/);
  assert.match(notifications, /Agent process/);
  assert.match(notifications, /Agent questions/);
  assert.match(notifications, /readableParagraphs/);
  assert.match(notifications, /agent-readable/);
  assert.match(notifications, /Notification investigation/);
  assert.match(css, /\.agent-readable/);
  assert.match(css, /\.notification-split/);
  assert.match(css, /grid-template-columns: 1fr 1fr/);
  assert.match(channels, /\/notification-channels/);
  assert.match(channels, /Slack/);
  assert.match(billing, /\/billing\/invoices/);
  assert.match(billing, /no payment processor/);
  assert.match(marketplace, /\/marketplace/);
  assert.match(marketplace, /Install/);
  assert.match(workflows, /Clone to edit/);
  assert.match(workflows, /workflow-canvas/);
  assert.match(vault, /\/vault/);
  assert.match(vault, /Values are never returned/);
  assert.match(css, /\.workflow-canvas/);
});

test("maintenance screens cover intake, tickets, and source control", () => {
  const board = readFileSync(join(root, "app", "maintenance", "page.tsx"), "utf8");
  const detail = readFileSync(join(root, "app", "projects", "[id]", "maintenance-panel.tsx"), "utf8");
  const dialog = readFileSync(join(root, "components", "Dialog.tsx"), "utf8");
  assert.match(board, /Upload ZIP/);
  assert.match(board, /Connect repository/);
  assert.match(board, /Waiting or blocked/);
  assert.match(board, /Add project/);
  assert.match(detail, /Confirm profiles/);
  assert.match(detail, /Mark complete/);
  assert.match(detail, /Source control/);
  assert.match(repositoryPanel, /Download source/);
  assert.match(repositoryPanel, /source\/file/);
  assert.match(repositoryPanel, /source-tree/);
  assert.match(repositoryPanel, /source-changed/);
  assert.match(repositoryPanel, /folderChanged/);
  assert.match(css, /\.source-changed/);
  assert.match(repositoryPanel, /is-added/);
  assert.match(repositoryPanel, /is-edited/);
  assert.match(repositoryPanel, /is-removed/);
  assert.match(css, /\.source-line\.is-added/);
  assert.match(css, /\.source-line\.is-removed/);
  assert.match(repositoryPanel, /<details/);
  assert.match(css, /\.source-tree/);
  assert.match(repositoryPanel, /Commits/);
  assert.match(repositoryPanel, /on GitHub/);
  assert.match(css, /\.source-split/);
  assert.match(detail, /Keep local git/);
  const overview = readFileSync(join(root, "app", "projects", "[id]", "project-overview.tsx"), "utf8");
  assert.match(detail, /New ticket/);
  assert.match(detail, /maint-ticket-drawer/);
  assert.match(detail, /<details/);
  assert.match(detail, /setTicketsOpen\(true\)/);
  assert.match(detail, /maint-ticket-edit/);
  assert.match(detail, /maint-ticket-description/);
  assert.match(css, /\.maint-ticket-description/);
  assert.match(detail, /maint-chat-panel/);
  assert.match(detail, /maint-edit/);
  assert.match(detail, /is-chatting/);
  assert.match(detail, /maint-ticket-edit[\s\S]*maint-chat-panel/);
  assert.match(detail, /aria-label="Ticket conversation"/);
  assert.match(detail, /Talk to agent/);
  assert.match(detail, /Maximize/);
  assert.match(detail, /dialog-large|large/);
  assert.match(css, /\.dialog-large/);
  assert.match(detail, /Apply with ticket agent/);
  assert.match(overview, /Open live site/);
  assert.match(overview, /Stop/);
  assert.match(overview, /apiDelete/);
  assert.match(detail, /Completed tickets/);
  assert.match(detail, /maint-completed-drawer/);
  assert.match(detail, /completed_tickets/);
  assert.match(overview, /Live site/);
  assert.match(overview, /live-light/);
  assert.match(overview, /Live site is running/);
  assert.match(overview, /reachable/);
  assert.match(overview, /\/maintenance\/\$\{projectId\}\/preview/);
  assert.match(detail, /Ticket steps/);
  assert.match(css, /\.live-light\.is-up/);
  assert.match(css, /\.live-light\.is-down/);
  assert.match(detail, /<Dialog/);
  assert.match(dialog, /role="dialog"/);
  assert.match(css, /\.dialog-backdrop/);
});

test("team page can add members and change roles", () => {
  const teamPage = readFileSync(join(root, "app", "team", "team-client.tsx"), "utf8");
  assert.match(teamPage, /\/team\/members/);
  assert.match(teamPage, /Add member/);
  assert.match(teamPage, /viewer/);
  assert.match(teamPage, /admin/);
});

test("running status is green and animated", () => {
  const overview = readFileSync(join(root, "app", "projects", "[id]", "project-overview.tsx"), "utf8");
  const maintenance = readFileSync(join(root, "app", "projects", "[id]", "maintenance-panel.tsx"), "utf8");
  assert.match(css, /@keyframes running-pulse/);
  assert.match(css, /\.is-running/);
  assert.match(overview, /is-running/);
  assert.match(maintenance, /is-running/);
  assert.match(factoryRun, /is-running/);
  assert.match(projectList, /status-running|is-running/);
});

test("projects show when they have been switched to maintenance", () => {
  const maintenanceSwitch = readFileSync(join(root, "app", "projects", "[id]", "maintenance-switch.tsx"), "utf8");
  const dashboard = readFileSync(join(root, "app", "page.tsx"), "utf8");
  assert.match(projectList, /project.category === "maintenance"/);
  assert.match(projectList, /Maintenance/);
  assert.match(studio, /project.category === "maintenance"/);
  assert.match(studio, /chip-maintenance/);
  assert.match(maintenanceSwitch, /This project is in maintenance/);
  assert.match(maintenanceSwitch, /Tickets and source control are on this project/);
  assert.match(dashboard, /p.category === "maintenance"/);
  assert.match(css, /\.project-maintenance/);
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
