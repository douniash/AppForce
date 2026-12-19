import assert from "node:assert/strict";
import test from "node:test";
import { cardActivity, projectActivity } from "../lib/project-activity.mjs";

test("project activity animates while a task is running", () => {
  const activity = projectActivity({
    status: "running",
    tasks: [{ title: "Mobile implementation", status: "running" }],
  });
  assert.equal(activity.state, "working");
  assert.equal(activity.animate, true);
  assert.match(activity.detail, /Mobile implementation/);
});

test("project activity stops animating when the run is blocked", () => {
  const activity = projectActivity({
    status: "blocked",
    tasks: [{ title: "Mobile implementation", status: "blocked" }],
  });
  assert.equal(activity.state, "stopped");
  assert.equal(activity.animate, false);
  assert.match(activity.detail, /stopped/);
});

test("project cards use the latest run status", () => {
  assert.equal(cardActivity({ latest_run_status: "running", active_task_title: "API tests" }).animate, true);
  assert.equal(cardActivity({ latest_run_status: "blocked", active_task_title: "Mobile implementation" }).label, "Stopped");
  assert.equal(cardActivity({}).state, "idle");
});
