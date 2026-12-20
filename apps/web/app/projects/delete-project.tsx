"use client";

import { apiDelete } from "@/lib/api";

export type ProjectDeleteResult = {
  id: string;
  deleted: boolean;
  github_repo_deleted: boolean;
  containers_stopped: number;
  detail: string | null;
};

export function confirmDeleteProject(name: string): boolean {
  const typed = window.prompt(
    `Delete "${name}" and its local files, worktrees, Docker leftovers, and GitHub repository? Type the project name to confirm.`,
  );
  return typed === name;
}

export async function deleteProjectById(projectId: string): Promise<ProjectDeleteResult> {
  return apiDelete<ProjectDeleteResult>(`/projects/${projectId}`);
}
