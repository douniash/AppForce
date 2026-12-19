import assert from "node:assert/strict";
import test from "node:test";
import {
  formatProjectDate,
  matchesProjectTab,
  matchesProjectType,
  projectType,
} from "../lib/project-cards.mjs";

test("project cards use real profile types and status tabs", () => {
  assert.equal(projectType([{ profile_key: "web-next" }, { profile_key: "rest-fastapi" }]), "Web application");
  assert.equal(projectType([{ profile_key: "mobile-flutter" }]), "Mobile app");
  assert.equal(projectType([{ profile_key: "mobile-maui" }]), "Mobile app");
  assert.equal(projectType([{ profile_key: "rest-fastapi" }]), "API");
  assert.equal(matchesProjectTab("planned", "progress"), true);
  assert.equal(matchesProjectTab("completed", "progress"), false);
  assert.equal(matchesProjectTab("archived", "archived"), true);
  assert.equal(matchesProjectType([{ profile_key: "web-next" }], "Web application"), true);
  assert.equal(matchesProjectType([{ profile_key: "web-next" }], "Mobile app"), false);
  assert.equal(formatProjectDate("2026-12-19T18:35:04.810810+02:00"), "19 Dec 2026");
});
