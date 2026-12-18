import { RequirementsStudio } from "./requirements-studio";

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <div className="studio-page">
      <RequirementsStudio projectId={id} />
    </div>
  );
}