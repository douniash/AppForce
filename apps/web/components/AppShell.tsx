import { HelpProvider } from "./HelpProvider";
import { PageHelp } from "./PageHelp";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <HelpProvider>
      <div className="shell">
        <Sidebar />
        <div className="workspace">
          <Topbar />
          <main>
            <PageHelp />
            {children}
          </main>
        </div>
      </div>
    </HelpProvider>
  );
}
