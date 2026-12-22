"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";
import { breadcrumbFor } from "@/lib/nav";
import { useHelp } from "./HelpProvider";
import { useThemeToggle } from "./ThemeProvider";

type Notification = { read_at: string | null };
type AuthStatus = { email: string | null; display_name: string | null };

export function Topbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [unread, setUnread] = useState(0);
  const [account, setAccount] = useState<string>("");
  const [menuOpen, setMenuOpen] = useState(false);
  const crumbs = breadcrumbFor(pathname);
  const help = useHelp();
  const theme = useThemeToggle();

  useEffect(() => {
    setMenuOpen(false);
    void apiGet<Notification[]>("/notifications")
      .then((rows) => setUnread(rows.filter((row) => !row.read_at).length))
      .catch(() => setUnread(0));
    void apiGet<AuthStatus>("/auth/status")
      .then((status) => setAccount(status.display_name || status.email || ""))
      .catch(() => setAccount(""));
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (!target?.closest(".topbar-account")) setMenuOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("mousedown", close);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", close);
      window.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  async function onSignOut() {
    await apiPost("/auth/logout");
    router.replace("/login");
    router.refresh();
  }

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
      <div className="topbar-tools">
        <Link href="/notifications" className="topbar-bell" aria-label="Notifications">
          Notifications
          {unread > 0 ? <span className="nav-badge">{unread}</span> : null}
        </Link>
        <button type="button" className="btn-ghost topbar-theme" onClick={() => theme.toggle()}>
          {theme.theme === "g10" ? "Dark theme" : "Light theme"}
        </button>
        <button
          type="button"
          className="topbar-help"
          aria-label="Help"
          aria-expanded={help.open}
          aria-controls="page-help"
          onClick={() => {
            help.toggle();
            if (!help.open) {
              window.setTimeout(() => document.getElementById("page-help")?.scrollIntoView({ block: "nearest" }), 0);
            }
          }}
        >
          ?
        </button>
      </div>
      <div className="topbar-account">
        <button
          type="button"
          className="btn-ghost topbar-user"
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((open) => !open)}
        >
          {account || "Account"}
        </button>
        {menuOpen && (
          <div className="topbar-menu" role="menu">
            <Link href="/account" role="menuitem" onClick={() => setMenuOpen(false)}>
              Account settings
            </Link>
            <button type="button" role="menuitem" onClick={() => void onSignOut()}>
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
