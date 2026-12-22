import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { WATCHED_SOURCES } from "../lib/config.mjs";
import {
  createRunQueue,
  isWatchedSource,
  serialize,
} from "../lib/watch-sources.mjs";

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

test("queues from before and after a restart never sync at the same time", async () => {
  let runs = 0;
  let active = 0;
  /** @type {PromiseWithResolvers<void>[]} */
  const started = [Promise.withResolvers(), Promise.withResolvers()];
  /** @type {PromiseWithResolvers<void>} */
  const firstRun = Promise.withResolvers();
  const sync = serialize(async () => {
    runs += 1;
    active += 1;
    assert.equal(active, 1);
    started[runs - 1].resolve();
    if (runs === 1) await firstRun.promise;
    active -= 1;
  });
  /** @type {PromiseWithResolvers<void>} */
  const secondRequested = Promise.withResolvers();
  const beforeRestart = createRunQueue(sync, 1);
  const afterRestart = createRunQueue(() => {
    const run = sync();
    secondRequested.resolve();
    return run;
  }, 1);

  beforeRestart();
  await started[0].promise;
  afterRestart();
  await secondRequested.promise;
  assert.equal(runs, 1);
  firstRun.resolve();
  await started[1].promise;
  assert.equal(runs, 2);
});

test("a failed run does not block the next one", async () => {
  let runs = 0;
  const run = serialize(async () => {
    runs += 1;
    if (runs === 1) throw new Error("failed");
    return runs;
  });

  await assert.rejects(run(), /failed/);
  assert.equal(await run(), 2);
});
