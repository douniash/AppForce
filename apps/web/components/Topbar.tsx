"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { breadcrumbFor } from "@/lib/nav";

type Notification = { read_at: string | null };

export function Topbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [unread, setUnread] = useState(0);
  const crumbs = breadcrumbFor(pathname);

  useEffect(() => {
    void apiGet<Notification[]>("/notifications")
      .then((rows) => setUnread(rows.filter((row) => !row.read_at).length))
      .catch(() => setUnread(0));
  }, [pathname]);

  function onSearch(event: FormEvent) {
    event.preventDefault();
    const next = query.trim();
    router.push(next ? `/projects?q=${encodeURIComponent(next)}` : "/projects");
  }

  return (
    <header className="app-topbar">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        {crumbs.map((crumb, index) => (
          <span key={crumb}>
            {index > 0 ? <span className="breadcrumb-sep">/</span> : null}
            {crumb}
          </span>
        ))}
      </nav>
      <form className="topbar-search" onSubmit={onSearch} role="search">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search projects..."
          aria-label="Search projects"
        />
      </form>
      <Link href="/notifications" className="topbar-bell" aria-label="Notifications">
        Notifications
        {unread > 0 ? <span className="nav-badge">{unread}</span> : null}
      </Link>
    </header>
  );
}
