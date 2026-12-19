export function filterProjects<T extends { name?: string }>(projects: T[], query: string): T[];
