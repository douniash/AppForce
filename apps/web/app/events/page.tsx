import { EventsClient } from "./events-client";

export default function EventsPage() {
  return (
    <div className="events-page">
      <p className="studio-eyebrow">Operations</p>
      <h2 className="section-title">Event viewer</h2>
      <p className="muted events-lead">
        Live picture of the factory: where a run is stuck, pending approvals, the worker queue,
        sandbox commands, and every agent call.
      </p>
      <EventsClient />
    </div>
  );
}
