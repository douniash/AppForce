export function projectActivity(run) {
  if (!run) {
    return {
      state: "idle",
      label: "Idle",
      detail: "No build run yet.",
      animate: false,
    };
  }

  const tasks = run.tasks ?? [];
  const running = tasks.find((task) => task.status === "running");
  const ready = tasks.find((task) => task.status === "ready");
  const blocked = tasks.find((task) => task.status === "blocked");

  if (run.status === "running" || run.status === "pending") {
    if (running) {
      return {
        state: "working",
        label: "Working",
        detail: `${running.title} is running.`,
        animate: true,
      };
    }
    if (ready) {
      return {
        state: "working",
        label: "Working",
        detail: `${ready.title} is queued.`,
        animate: true,
      };
    }
    return {
      state: "working",
      label: "Working",
      detail: "The factory is moving to the next task.",
      animate: true,
    };
  }

  if (run.status === "blocked") {
    const reason =
      run.open_gate === "architecture"
        ? "Waiting for architecture approval."
        : run.open_gate === "merge"
          ? "Waiting for merge approval."
          : blocked
            ? `${blocked.title} stopped.`
            : "Waiting for your approval.";
    return {
      state: "stopped",
      label: "Stopped",
      detail: reason,
      animate: false,
    };
  }

  if (run.status === "paused") {
    return {
      state: "paused",
      label: "Paused",
      detail: "The run is paused.",
      animate: false,
    };
  }

  if (run.status === "succeeded") {
    return {
      state: "done",
      label: "Finished",
      detail: "The build run completed.",
      animate: false,
    };
  }

  if (run.status === "failed" || run.status === "cancelled") {
    return {
      state: "stopped",
      label: run.status === "cancelled" ? "Cancelled" : "Failed",
      detail: "The build run is not active.",
      animate: false,
    };
  }

  return {
    state: "idle",
    label: run.status,
    detail: "No active factory work.",
    animate: false,
  };
}

export function cardActivity(project) {
  const status = project?.latest_run_status;
  const title = project?.active_task_title;
  if ((project?.running_agents ?? 0) > 0 || status === "running" || status === "pending") {
    return {
      state: "working",
      label: "Working",
      detail: title ? `${title} is in progress.` : "Factory work is in progress.",
      animate: true,
    };
  }
  if (status === "blocked") {
    return {
      state: "stopped",
      label: "Stopped",
      detail: title ? `${title} stopped.` : "The run is waiting.",
      animate: false,
    };
  }
  if (status === "paused") {
    return {
      state: "paused",
      label: "Paused",
      detail: "The run is paused.",
      animate: false,
    };
  }
  if (status === "succeeded") {
    return {
      state: "done",
      label: "Finished",
      detail: "The build run completed.",
      animate: false,
    };
  }
  return {
    state: "idle",
    label: "Idle",
    detail: "No active factory work.",
    animate: false,
  };
}
