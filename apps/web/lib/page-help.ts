export type PageHelpContent = {
  title: string;
  purpose: string;
  actions: string[];
};

const HELP: Record<string, PageHelpContent> = {
  "/": {
    title: "Dashboard",
    purpose: "This is the control room. It shows what needs your attention across projects, cost, and today's notices.",
    actions: [
      "Open a project that is waiting for an answer or an approval.",
      "Read today's notification summary.",
      "Check platform status for the database, Docker, and GitHub.",
    ],
  },
  "/projects": {
    title: "Projects",
    purpose: "This page lists every application in the workspace and is where a new project starts.",
    actions: [
      "Create a project and choose web, API, or Flutter Android.",
      "Connect an existing GitHub repository for maintenance or enhancement.",
      "Search, filter, open, or delete a project.",
      "See which projects are in maintenance.",
    ],
  },
  "/projects/detail": {
    title: "Project",
    purpose: "This page is the one workspace for an application. It shows status, the current step, whether an agent is running, and the open work.",
    actions: [
      "Read the status, current step, and running agent at the top.",
      "Open Requirements to answer the Analyst and approve the plan.",
      "Open Build after the plan is approved.",
      "Open Maintenance on the same project for tickets, the live site, and source control.",
      "Connect or scan a repository, and watch cost, from the project tabs.",
      "On a maintenance project, Repository lists every file, previews the selected file, downloads the source, and shows every commit.",
      "In Repository, green marks a file or line added or edited since the previous completed version. Red marks a removed file or line.",
      "An exclamation mark appears next to a file or folder that changed.",
      "Repository shows a large Loading repository message while the files and commits are loading.",
    ],
  },
  "/maintenance": {
    title: "Maintenance",
    purpose: "This page brings in an existing application and tracks tickets that update it.",
    actions: [
      "Add a project from GitHub or a ZIP in the Add project popup.",
      "Read draft, running, and waiting tickets.",
      "Open a maintenance project to work on its tickets.",
    ],
  },
  "/maintenance/detail": {
    title: "Maintenance project",
    purpose: "This page confirms the stack, opens tickets, and shows source control for each ticket branch.",
    actions: [
      "Choose local git or a private GitHub repo after a ZIP upload.",
      "Confirm the profiles AppForge can work with.",
      "Open a ticket from the list. The ticket editor replaces the new ticket form and shows the ticket steps.",
      "Talk to the ticket agent when the ticket needs a decision. The conversation opens on the right of the ticket editor, in its own panel. Maximize opens it in a large popup.",
      "After approval, the ticket agent applies the change on the ticket branch and pushes that branch to GitHub.",
      "Mark complete commits the ticket, merges it into develop, and pushes develop so the next ticket keeps the change.",
      "Repository shows the files as a folder tree. Select a file to preview it, or download the source.",
      "The live site link appears next to the project name only when the site is ready to open in a browser. Stop turns the running site off.",
      "The new ticket form is open until a ticket is selected. Tickets stay on the left and open when a ticket is still open.",
      "Completed tickets stay in a collapsed panel under the open tickets.",
    ],
  },
  "/approvals": {
    title: "Approvals",
    purpose: "This page collects decisions that block a project until you approve or reject them.",
    actions: [
      "Review an open plan, architecture, or merge request.",
      "Approve or reject with a note.",
      "Open History to see past decisions.",
    ],
  },
  "/agents": {
    title: "AI Agents",
    purpose: "This page is the agent registry. It shows each role, its limits, and scores from finished tasks.",
    actions: [
      "Search and filter agents by status or model class.",
      "Read first-pass rate, success, and average cost.",
      "Change agent limits if you are the owner or an admin.",
    ],
  },
  "/models": {
    title: "AI Models",
    purpose: "This page shows which providers and models the factory uses, and whether API keys are stored.",
    actions: [
      "See the primary and fallback model for each class.",
      "Save an Anthropic or OpenAI key. The value is not shown again.",
      "Run a ping, or a two-model benchmark when you choose to.",
    ],
  },
  "/workflows": {
    title: "Workflows",
    purpose: "This page shows factory templates as cards, in the order tasks wait on each other.",
    actions: [
      "Open a built-in template and read its steps.",
      "Clone a template to edit it. Built-in templates stay read-only.",
      "Change a cloned step title and leave the field to save.",
    ],
  },
  "/marketplace": {
    title: "Marketplace",
    purpose: "This page is a local catalog. Installing an item adds it to this workspace only.",
    actions: [
      "Read what each catalog item does.",
      "Install Docs writer or Review only.",
      "Confirm the installed item on Agents or Workflows.",
    ],
  },
  "/knowledge": {
    title: "Knowledge Base",
    purpose: "This page stores selected memory records that agents can receive later. The full repository is not sent.",
    actions: [
      "Filter records by project.",
      "Read global, project, agent, and task memory.",
      "Open the related project from a project record.",
    ],
  },
  "/events": {
    title: "Event viewer",
    purpose: "This page shows where factory work is stuck: runs, approvals, the worker queue, sandbox commands, and agent calls.",
    actions: [
      "Find a blocked or running task.",
      "Read the latest events for a run.",
      "Retry or inspect a task when the viewer offers that action.",
    ],
  },
  "/notifications": {
    title: "Notifications",
    purpose: "This page lists in-app notices and optional external channels for the same events.",
    actions: [
      "Read today's summary and mark a notice as read.",
      "Investigate opens the notification agent on the right, with its process and questions.",
      "Add a webhook, Slack, Teams, or Telegram URL that you already have.",
      "Send a test to a channel or remove it.",
    ],
  },
  "/billing": {
    title: "Billing",
    purpose: "This page turns recorded AI usage into a local monthly invoice. It does not charge a card.",
    actions: [
      "Read this month's usage in EUR.",
      "Generate a draft invoice from recorded usage.",
      "Issue the invoice or mark it paid as bookkeeping.",
    ],
  },
  "/team": {
    title: "Team",
    purpose: "This page manages the local team and the role of each member.",
    actions: [
      "See who belongs to the team and your own role.",
      "Add a member with email, name, password, and role if you are owner or admin.",
      "Change a role or remove a member. The owner cannot be removed.",
    ],
  },
  "/vault": {
    title: "Vault",
    purpose: "This page stores named secrets in the Windows credential store. Values are never shown after save.",
    actions: [
      "See which secret names are set.",
      "Save a new named secret if you are the owner.",
      "Delete a secret you no longer need.",
    ],
  },
  "/settings": {
    title: "Settings",
    purpose: "This page shows the platform status and the public API tokens. AI Agents, AI Models, and Workflows open from the settings menu.",
    actions: [
      "Read Overall for the owner, database, Docker, and GitHub status.",
      "Open AI Agents, AI Models, or Workflows from the settings menu.",
      "Create or revoke a personal API token for /v1.",
    ],
  },
  "/account": {
    title: "Account settings",
    purpose: "This page changes your password and two-factor authentication.",
    actions: [
      "Change your password.",
      "Turn TOTP on with a QR code, or turn it off.",
      "Store the recovery codes when two-factor authentication is enabled.",
    ],
  },
  "/login": {
    title: "Sign in",
    purpose: "This page opens the workspace. The first visit asks the owner to set a password.",
    actions: [
      "Set the owner password on first run.",
      "Sign in with team email and password.",
      "Enter an authenticator or recovery code if two-factor authentication is on.",
    ],
  },
};

export function helpFor(pathname: string): PageHelpContent {
  if (pathname.startsWith("/projects/") && pathname !== "/projects") {
    return HELP["/projects/detail"];
  }
  if (pathname.startsWith("/maintenance/") && pathname !== "/maintenance") {
    return HELP["/maintenance/detail"];
  }
  if (pathname.startsWith("/settings/agents")) return HELP["/agents"];
  if (pathname.startsWith("/settings/models")) return HELP["/models"];
  if (pathname.startsWith("/settings/workflows")) return HELP["/workflows"];
  return HELP[pathname] ?? {
    title: "AppForge AI",
    purpose: "This workspace plans, builds, and reviews applications with agents.",
    actions: ["Use the menu to open a page.", "Use ? to read what the current page is for."],
  };
}

export const PAGE_HELP_PATHS = Object.keys(HELP);
