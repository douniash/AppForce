import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="shell">
      <Sidebar />
      <div className="workspace">
        <Topbar />
        <main>{children}</main>
      </div>
    </div>
  );
}
