import { Suspense } from "react";
import { ProjectList } from "./project-list";

export default function ProjectsPage() {
  return (
    <Suspense fallback={<p className="muted">Loading projects…</p>}>
      <ProjectList />
    </Suspense>
  );
}
