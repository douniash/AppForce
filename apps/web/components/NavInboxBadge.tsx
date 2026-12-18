"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";

type Inbox = {
  pending_answers_total: number;
  open_approvals_total: number;
};

export function NavInboxBadge() {
  const [total, setTotal] = useState(0);

  const refresh = () => {
    void apiGet<Inbox>("/platform/inbox")
      .then((inbox) => setTotal(inbox.pending_answers_total + inbox.open_approvals_total))
      .catch(() => setTotal(0));
  };

  useEffect(() => {
    refresh();
    const onInbox = () => refresh();
    window.addEventListener("inbox-changed", onInbox);
    return () => window.removeEventListener("inbox-changed", onInbox);
  }, []);

  if (total <= 0) return null;
  return <span className="nav-badge" title="Pending answers or approvals">{total}</span>;
}