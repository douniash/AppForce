"use client";

import { usePathname } from "next/navigation";
import { helpFor } from "@/lib/page-help";
import { useHelp } from "./HelpProvider";

export function PageHelp() {
  const pathname = usePathname();
  const { open, setOpen } = useHelp();
  const help = helpFor(pathname);

  if (!open) return null;

  return (
    <section className="page-help card" id="page-help" aria-labelledby="page-help-title">
      <div className="page-help-head">
        <div>
          <p className="studio-eyebrow">Help</p>
          <h3 id="page-help-title">{help.title}</h3>
        </div>
        <button type="button" className="btn-ghost" onClick={() => setOpen(false)}>
          Hide help
        </button>
      </div>
      <p>
        <strong>What this page is for.</strong> {help.purpose}
      </p>
      <p>
        <strong>What you can do here</strong>
      </p>
      <ul>
        {help.actions.map((action) => (
          <li key={action}>{action}</li>
        ))}
      </ul>
    </section>
  );
}
