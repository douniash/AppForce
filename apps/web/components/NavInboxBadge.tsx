"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";

type Inbox = {
  open_approvals_total: number;
};

export function NavInboxBadge() {
  const pathname = usePathname();
  const [total, setTotal] = useState(0);

  const refresh = () => {
    void apiGet<Inbox>("/platform/inbox")
      .then((inbox) => setTotal(inbox.open_approvals_total))
      .catch(() => setTotal(0));
  };

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 4000);
    const onInbox = () => refresh();
    window.addEventListener("inbox-changed", onInbox);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("inbox-changed", onInbox);
    };
  }, [pathname]);

  if (total <= 0) return null;
  return (
    <span className="nav-badge" title="Pending approvals">
      {total}
    </span>
  );
}
