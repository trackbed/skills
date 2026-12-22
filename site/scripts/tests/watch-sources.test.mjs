import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { WATCHED_SOURCES } from "../lib/config.mjs";
import { createRunQueue, isWatchedSource } from "../lib/watch-sources.mjs";

const repoRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../..",
);

test("watches sources that exist", () => {
  for (const source of WATCHED_SOURCES) {
    assert.ok(existsSync(path.join(repoRoot, source)), source);
  }
});

test("syncs for the sources and never for the sync's own output", () => {
  /** @param {string} repoPath */
  const watched = (repoPath) => isWatchedSource(path.join(repoRoot, repoPath));

  assert.ok(watched("README.md"));
  assert.ok(watched("trackbed/docs/usage/pr-create.md"));
  assert.ok(watched("trackbed/skills/pr:create/SKILL.md"));
  assert.equal(watched("trackbed/README.md"), false);
  // These would make every sync start another one.
  assert.equal(watched("site/src/content/docs/index.md"), false);
  assert.equal(watched("site/src/generated/site.json"), false);
});

test("runs once per burst, and again for a request during a run", async () => {
  let runs = 0;
  /** @type {PromiseWithResolvers<void>[]} */
  const started = [Promise.withResolvers(), Promise.withResolvers()];
  /** @type {PromiseWithResolvers<void>} */
  const firstRun = Promise.withResolvers();
  const request = createRunQueue(async () => {
    runs += 1;
    started[runs - 1].resolve();
    if (runs === 1) await firstRun.promise;
  }, 1);

  request();
  request();
  await started[0].promise;
  request();
  request();
  assert.equal(runs, 1);
  firstRun.resolve();
  await started[1].promise;
  assert.equal(runs, 2);
});
