"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NavInboxBadge } from "./NavInboxBadge";
import { NAV_FOOTER, NAV_GROUPS, isActivePath, type NavItem } from "@/lib/nav";

function NavEntry({ item, pathname }: { item: NavItem; pathname: string }) {
  if (!item.href) {
    return (
      <span className="nav-disabled" title={item.reason} aria-disabled="true">
        {item.label}
      </span>
    );
  }
  const active = isActivePath(pathname, item.href);
  return (
    <Link href={item.href} className={active ? "active" : undefined}>
      <span>{item.label}</span>
      {item.badge ? <NavInboxBadge /> : null}
    </Link>
  );
}

function groupIsActive(items: NavItem[], pathname: string) {
  return items.some((item) => item.href && isActivePath(pathname, item.href));
}

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="app-sidebar">
      <Link href="/" className="brand">
        <span className="brand-mark" aria-hidden />
        AppForge AI
      </Link>
      <div className="workspace-chip">Personal workspace</div>
      <Link href="/projects" className="new-project-btn">
        New project
      </Link>
      <nav aria-label="Primary">
        {NAV_GROUPS.map((group) => (
          <details key={group.label} className="nav-group" open={groupIsActive(group.items, pathname) || group.label === "Workspace"}>
            <summary className="nav-group-label">{group.label}</summary>
            <ul>
              {group.items.map((item) => (
                <li key={item.id}>
                  <NavEntry item={item} pathname={pathname} />
                </li>
              ))}
            </ul>
          </details>
        ))}
      </nav>
      <details className="nav-group sidebar-footer" open>
        <summary className="nav-group-label">Administration</summary>
        {NAV_FOOTER.map((item) => (
          <NavEntry key={item.id} item={item} pathname={pathname} />
        ))}
      </details>
    </aside>
  );
}
