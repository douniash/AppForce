import { ProjectWorkspace } from "./project-workspace";

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <div className="studio-page">
      <ProjectWorkspace projectId={id} />
    </div>
  );
}