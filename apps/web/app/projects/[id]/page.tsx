import Link from "next/link";
import { RequirementsStudio } from "./requirements-studio";

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <>
      <p>
        <Link href="/projects">← Projects</Link>
      </p>
      <h2>Requirements Studio</h2>
      <RequirementsStudio projectId={id} />
    </>
  );
}