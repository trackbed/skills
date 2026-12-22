// @ts-check

import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { WATCHED_SOURCES } from "./config.mjs";

/** @import {AstroIntegration} from "astro" */

const siteRoot = fileURLToPath(new URL("../../", import.meta.url));
const repoRoot = path.resolve(siteRoot, "..");

/** One save can touch several files, and some editors replace a file in steps. */
const SETTLE_MS = 100;

/**
 * Whether a change to `file` can change what the sync writes.
 * @param {string} file
 */
export function isWatchedSource(file) {
  const repoPath = path.relative(repoRoot, file).split(path.sep).join("/");
  return WATCHED_SOURCES.some(
    (source) => repoPath === source || repoPath.startsWith(`${source}/`),
  );
}

/**
 * Run `task` once a burst of requests settles, never twice at the same time. A
 * request that arrives during a run starts another run after it.
 * @param {() => Promise<void>} task
 * @param {number} [settleMs]
 */
export function createRunQueue(task, settleMs = SETTLE_MS) {
  /** @type {NodeJS.Timeout | undefined} */
  let timer;
  let running = false;
  let requestedAgain = false;

  const run = async () => {
    running = true;
    requestedAgain = false;
    await task();
    running = false;
    if (requestedAgain) request();
  };
  const request = () => {
    if (running) {
      requestedAgain = true;
      return;
    }
    clearTimeout(timer);
    timer = setTimeout(run, settleMs);
  };
  return request;
}

/**
 * Wrap `task` so a call waits for every earlier call to finish.
 * @template T
 * @param {() => Promise<T>} task
 * @returns {() => Promise<T>}
 */
export function serialize(task) {
  /** @type {Promise<unknown>} */
  let last = Promise.resolve();
  return () => {
    const next = last.then(task, task);
    last = next;
    return next;
  };
}

/**
 * Run the sync in its own process, so it uses the current `config.mjs` and an
 * error in a half-finished edit cannot stop the dev server. The sync prints
 * its own errors.
 * @returns {Promise<boolean>} whether the sync succeeded
 */
function startSync() {
  return new Promise((resolve) => {
    spawn(
      process.execPath,
      [path.join(siteRoot, "scripts/sync-content.mjs")],
      // Astro reads its keyboard shortcuts from stdin.
      { stdio: ["ignore", "inherit", "inherit"] },
    )
      .on("error", (error) => {
        console.error(error);
        resolve(false);
      })
      .on("close", (code) => resolve(code === 0));
  });
}

/**
 * A server restart creates a new run queue while the old one may still have a
 * sync running or due. Node keeps this module loaded across restarts, so all
 * queues share this function and two syncs never write at the same time.
 */
const runSync = serialize(startSync);

/**
 * Sync again whenever a source changes while `astro dev` runs. Astro reloads
 * the changed pages itself. It reads the sidebar with its configuration, so a
 * changed sidebar restarts the server in place.
 * @returns {AstroIntegration}
 */
export function syncOnSourceChange() {
  let restarted = false;
  return {
    name: "trackbed-sync-on-source-change",
    hooks: {
      "astro:config:setup": ({ command, isRestart, addWatchFile }) => {
        if (command !== "dev") return;
        restarted = isRestart;
        addWatchFile(path.join(siteRoot, "src/generated/site.json"));
      },
      "astro:server:setup": ({ server, logger }) => {
        const requestSync = createRunQueue(async () => {
          if (!(await runSync())) {
            logger.error(
              "Sync failed. Still serving the last good version; save a fix to sync again.",
            );
          }
        });
        server.watcher.add(
          WATCHED_SOURCES.map((source) => path.join(repoRoot, source)),
        );
        server.watcher.on("all", (_event, file) => {
          if (isWatchedSource(file)) requestSync();
        });
        // A restart replaces the watcher, which can miss an edit made meanwhile.
        if (restarted) requestSync();
      },
    },
  };
}
