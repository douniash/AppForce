"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NavInboxBadge } from "./NavInboxBadge";

const links: { href: string; label: string; badge?: boolean }[] = [
  { href: "/", label: "Dashboard", badge: true },
  { href: "/projects", label: "Projects" },
  { href: "/approvals", label: "Approvals" },
  { href: "/events", label: "Event viewer" },
  { href: "/notifications", label: "Notifications" },
  { href: "/agents", label: "Agent Registry" },
  { href: "/models", label: "AI Models" },
  { href: "/settings", label: "Settings" },
];

export function Nav() {
  const pathname = usePathname();
  return (
    <nav className="app-nav">
      <h1>
        <span className="brand-mark" aria-hidden />
        AppForge AI
      </h1>
      <ul>
        {links.map((link) => {
          const active =
            link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
          return (
            <li key={link.href}>
              <Link href={link.href} className={active ? "active" : undefined}>
                {link.label}
                {link.badge ? <NavInboxBadge /> : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}