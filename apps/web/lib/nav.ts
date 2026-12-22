import navItems from "./nav-items.json";

export type NavItem = {
  id: string;
  label: string;
  href: string | null;
  reason?: string;
  badge?: boolean;
};

export type NavGroup = {
  label: string;
  items: NavItem[];
};

export const NAV_GROUPS = navItems.groups as NavGroup[];
export const NAV_FOOTER = navItems.footer as NavItem[];

export function breadcrumbFor(pathname: string): string[] {
  if (pathname === "/") return ["Dashboard"];
  if (pathname.startsWith("/projects/") && pathname !== "/projects") return ["Projects", "Project"];
  if (pathname === "/account") return ["Account settings"];
  if (pathname.startsWith("/settings/agents")) return ["Settings", "AI Agents"];
  if (pathname.startsWith("/settings/models")) return ["Settings", "AI Models"];
  if (pathname.startsWith("/settings/workflows")) return ["Settings", "Workflows"];
  const match = [...NAV_GROUPS.flatMap((group) => group.items), ...NAV_FOOTER].find(
    (item) => item.href && item.href !== "/" && pathname.startsWith(item.href),
  );
  return match ? [match.label] : ["AppForge AI"];
}

export function isActivePath(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
