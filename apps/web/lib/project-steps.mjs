const BUILD_STEPS = ["Requirements", "Plan", "Approval", "Build", "Ready"];
const MAINTENANCE_STEPS = ["Intake", "Profiles", "Tickets", "Review"];
const TICKET_STEPS = ["Draft", "Plan", "Approval", "Agent", "Review", "Complete"];

function mark(labels, current, invalid = false) {
  return labels.map((label, index) => ({
    label,
    state: index < current ? "complete" : index === current ? (invalid ? "invalid" : "current") : "incomplete",
  }));
}

export function buildProjectSteps(status) {
  if (status === "completed" || status === "archived") return mark(BUILD_STEPS, BUILD_STEPS.length);
  if (status === "ready_for_review") return mark(BUILD_STEPS, 4);
  if (status === "planned" || status === "building" || status === "running" || status === "paused" || status === "blocked" || status === "failed") {
    return mark(BUILD_STEPS, 3, status === "blocked" || status === "failed");
  }
  if (status === "awaiting_plan_approval") return mark(BUILD_STEPS, 2);
  if (status === "requirements") return mark(BUILD_STEPS, 0);
  return mark(BUILD_STEPS, 0);
}

export function maintenanceProjectSteps(detail) {
  if (!detail) return mark(MAINTENANCE_STEPS, 0);
  if (detail.repository?.needs_storage_choice) return mark(MAINTENANCE_STEPS, 0);
  if (!detail.profiles_confirmed) return mark(MAINTENANCE_STEPS, 1);
  const tickets = detail.tickets ?? [];
  if (tickets.some((ticket) => ticket.status === "running" || ticket.status === "blocked" || ticket.status === "awaiting_approval")) {
    return mark(MAINTENANCE_STEPS, 3, tickets.some((ticket) => ticket.status === "blocked"));
  }
  return mark(MAINTENANCE_STEPS, 2);
}

export function ticketSteps(status) {
  if (status === "archived" || status === "completed") return mark(TICKET_STEPS, TICKET_STEPS.length);
  if (status === "running") return mark(TICKET_STEPS, 4);
  if (status === "blocked") return mark(TICKET_STEPS, 3, true);
  if (status === "awaiting_approval") return mark(TICKET_STEPS, 2);
  if (status === "draft") return mark(TICKET_STEPS, 0);
  return mark(TICKET_STEPS, 1);
}

export function factorySteps(run) {
  const labels = ["Queued", "Running", "Review", "Done"];
  if (!run) return mark(labels, 0);
  if (run.status === "succeeded") return mark(labels, labels.length);
  if (run.status === "blocked") return mark(labels, 2, true);
  if (run.status === "failed" || run.status === "cancelled") return mark(labels, 1, true);
  if (run.status === "running" || run.status === "paused" || run.status === "pending") return mark(labels, 1);
  return mark(labels, 0);
}
