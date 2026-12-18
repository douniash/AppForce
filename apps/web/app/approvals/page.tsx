import { ApprovalsClient } from "./approvals-client";

export default function ApprovalsPage() {
  return (
    <>
      <h2>Approvals</h2>
      <p className="muted">Review and approve implementation plans before P3 execution.</p>
      <ApprovalsClient />
    </>
  );
}