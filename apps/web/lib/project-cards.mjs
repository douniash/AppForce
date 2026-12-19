export function projectType(profiles) {
  const keys = (profiles ?? []).map((profile) => profile.profile_key);
  if ((keys.includes("mobile-flutter") || keys.includes("mobile-maui")) && !keys.includes("web-next")) {
    return "Mobile app";
  }
  if (keys.includes("web-next")) return "Web application";
  if (keys.includes("rest-fastapi")) return "API";
  if (keys.includes("fabric-powerbi")) return "BI & reporting";
  return "Project";
}

export function matchesProjectTab(status, tab) {
  if (tab === "archived") return status === "archived";
  if (tab === "completed") return status === "completed";
  if (tab === "progress") return status !== "completed" && status !== "archived";
  return true;
}

export function matchesProjectType(profiles, type) {
  if (!type || type === "all") return true;
  return projectType(profiles) === type;
}

export function formatProjectDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Unknown date";
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
