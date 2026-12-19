import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const css = readFileSync(join(root, "app", "globals.css"), "utf8");
const workspace = readFileSync(join(root, "app", "projects", "[id]", "project-workspace.tsx"), "utf8");
const studio = readFileSync(join(root, "app", "projects", "[id]", "requirements-studio.tsx"), "utf8");
const projectList = readFileSync(join(root, "app", "projects", "project-list.tsx"), "utf8");
const factoryRun = readFileSync(join(root, "app", "projects", "[id]", "factory-run.tsx"), "utf8");

test("project workspace lays panels out in three even columns", () => {
  assert.match(css, /\.project-workspace\s*\{[^}]*grid-template-columns:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)/s);
  assert.match(css, /\.project-workspace\s*>\s*\.studio-hero\s*\{[^}]*grid-column:\s*1\s*\/\s*-1/s);
});

test("project workspace keeps factory, cost, and requirements as the three panels", () => {
  assert.match(workspace, /<FactoryRun/);
  assert.match(workspace, /<CostPanel/);
  assert.match(workspace, /<RequirementsStudio/);
  assert.match(studio, /className="studio-shell studio-body"/);
  assert.match(studio, /\{children\}/);
});

test("project page shows a live activity indicator", () => {
  assert.match(studio, /<ProjectActivity/);
  assert.match(css, /\.activity-dot\.is-live/);
  assert.match(css, /@keyframes pulse-dot/);
});

test("new projects select Flutter Android", () => {
  assert.match(projectList, /mobile-flutter/);
  assert.match(projectList, /mobile_target: mobile \? "android" : null/);
  assert.doesNotMatch(projectList, /option value="windows"/);
  assert.doesNotMatch(projectList, /profiles\.push\("mobile-maui"\)/);
});

test("factory panel names the Flutter Android sandbox", () => {
  assert.match(factoryRun, /Flutter Android/);
});
