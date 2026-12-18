import { ApprovalsClient } from "./approvals-client";

export default function ApprovalsPage() {
  return (
    <>
      <h2>Approvals</h2>
      <p className="muted">
        Review open plans and API contracts. Past approve and reject decisions are on the History
        tab.
      </p>
      <ApprovalsClient />
    </>
  );
}