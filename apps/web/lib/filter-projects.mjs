export function filterProjects(projects, query) {
  const needle = String(query ?? "")
    .trim()
    .toLowerCase();
  if (!needle) return projects;
  return projects.filter((project) => String(project.name ?? "").toLowerCase().includes(needle));
}
