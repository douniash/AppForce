export type ActivityView = {
  state: "idle" | "working" | "stopped" | "paused" | "done";
  label: string;
  detail: string;
  animate: boolean;
};

export function projectActivity(run: {
  status: string;
  open_gate?: string | null;
  tasks?: { title: string; status: string }[];
} | null): ActivityView;

export function cardActivity(project: {
  running_agents?: number;
  latest_run_status?: string | null;
  active_task_title?: string | null;
}): ActivityView;
