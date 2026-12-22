import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { filterProjects } from "../lib/filter-projects.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const nav = JSON.parse(readFileSync(join(root, "lib", "nav-items.json"), "utf8"));

function allItems() {
  return [...nav.groups.flatMap((group) => group.items), ...nav.footer];
}

test("existing routes stay reachable from the shell", () => {
  const hrefs = allItems()
    .map((item) => item.href)
    .filter(Boolean);
  for (const href of [
    "/",
    "/projects",
    "/maintenance",
    "/approvals",
    "/events",
    "/notifications",
    "/settings",
    "/team",
    "/knowledge",
    "/marketplace",
    "/billing",
    "/vault",
  ]) {
    assert.ok(hrefs.includes(href), href);
  }
  assert.equal(hrefs.includes("/agents"), false);
  assert.equal(hrefs.includes("/models"), false);
  assert.equal(hrefs.includes("/workflows"), false);
  const settingsNav = readFileSync(join(root, "app", "settings", "layout.tsx"), "utf8");
  assert.match(settingsNav, /\/settings\/agents/);
  assert.match(settingsNav, /\/settings\/models/);
  assert.match(settingsNav, /\/settings\/workflows/);
  assert.match(settingsNav, /Overall/);
});

test("screens that are not built yet stay disabled with a reason", () => {
  const disabled = allItems().filter((item) => !item.href);
  assert.ok(disabled.length >= 5);
  for (const item of disabled) {
    assert.equal(typeof item.reason, "string");
    assert.ok(item.reason.length > 8, item.label);
  }
  assert.ok(disabled.some((item) => item.id === "home"));
  assert.ok(disabled.some((item) => item.id === "deployments"));
});

test("approvals badge counts only open approvals", () => {
  const badge = readFileSync(join(root, "components", "NavInboxBadge.tsx"), "utf8");
  assert.match(badge, /open_approvals_total/);
  assert.doesNotMatch(badge, /pending_answers_total/);
});

test("project search matches real names and ignores empty queries", () => {
  const projects = [{ name: "GYM Online Booking" }, { name: "Other" }];
  assert.deepEqual(filterProjects(projects, ""), projects);
  assert.deepEqual(filterProjects(projects, "gym"), [{ name: "GYM Online Booking" }]);
  assert.deepEqual(filterProjects(projects, "missing"), []);
});
