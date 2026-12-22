"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

const SETTINGS_NAV = [
  { href: "/settings", label: "Overall" },
  { href: "/settings/agents", label: "AI Agents" },
  { href: "/settings/models", label: "AI Models" },
  { href: "/settings/workflows", label: "Workflows" },
];

export default function SettingsLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="settings-view">
      <nav className="settings-nav" aria-label="Settings">
        {SETTINGS_NAV.map((item) => {
          const active = item.href === "/settings" ? pathname === "/settings" : pathname.startsWith(item.href);
          return (
            <Link key={item.href} href={item.href} className={active ? "active" : undefined}>
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="settings-panel">{children}</div>
    </div>
  );
}
