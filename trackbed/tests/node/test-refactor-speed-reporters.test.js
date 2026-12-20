"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const scripts = path.resolve(__dirname, "../../skills/test:refactor/scripts");

/** @param {string} name */
async function reporter(name) {
  const url = pathToFileURL(path.join(scripts, name)).href;
  const module = await import(url);
  return new module.default();
}

/** @param {import('node:test').TestContext} t @param {() => void} report */
function printed(t, report) {
  /** @type {string[]} */
  const lines = [];
  t.mock.method(console, "log", (/** @type {string} */ line) =>
    lines.push(line),
  );
  report();
  return lines;
}

/** @param {string} fullName @param {string} state @param {number | undefined} duration */
function vitestTest(fullName, state, duration) {
  return {
    fullName,
    result: () => ({ state }),
    diagnostic: () => (duration === undefined ? undefined : { duration }),
  };
}

test("the Vitest reporter prints file setup without test time, then each run test", async (t) => {
  const speed = await reporter("vitest-speed-reporter.mjs");
  const testModule = {
    relativeModuleId: "src/slug.test.ts",
    diagnostic: () => ({ setupDuration: 4, collectDuration: 6, duration: 50 }),
    children: {
      allTests: () => [
        vitestTest("slugOf > a plain title", "passed", 10),
        vitestTest("slugOf > a skipped title", "skipped", 0),
        vitestTest("slugOf > a failing title", "failed", 25),
      ],
    },
  };

  const lines = printed(t, () => speed.onTestModuleEnd(testModule));

  assert.deepEqual(lines, [
    "file_ms 25.0 src/slug.test.ts",
    "test_ms 10.0 src/slug.test.ts > slugOf > a plain title",
    "test_ms 25.0 src/slug.test.ts > slugOf > a failing title",
  ]);
});

test("the Vitest reporter counts a test without a duration as zero", async (t) => {
  const speed = await reporter("vitest-speed-reporter.mjs");
  const testModule = {
    relativeModuleId: "src/a.test.ts",
    diagnostic: () => ({ setupDuration: 1, collectDuration: 2, duration: 3 }),
    children: { allTests: () => [vitestTest("pending", "pending", undefined)] },
  };

  const lines = printed(t, () => speed.onTestModuleEnd(testModule));

  assert.deepEqual(lines, [
    "file_ms 6.0 src/a.test.ts",
    "test_ms 0.0 src/a.test.ts > pending",
  ]);
});

test("the Vitest reporter names the file relative to the project root on Vitest 3", async (t) => {
  const speed = await reporter("vitest-speed-reporter.mjs");
  const testModule = {
    moduleId: "/repo/web/src/slug.test.ts",
    project: { config: { root: "/repo/web" } },
    diagnostic: () => ({ setupDuration: 1, collectDuration: 2, duration: 5 }),
    children: {
      allTests: () => [vitestTest("slugOf > a plain title", "passed", 2)],
    },
  };

  const lines = printed(t, () => speed.onTestModuleEnd(testModule));

  assert.deepEqual(lines, [
    "file_ms 6.0 src/slug.test.ts",
    "test_ms 2.0 src/slug.test.ts > slugOf > a plain title",
  ]);
});

test("the Playwright reporter prints each run test relative to rootDir, below the file", async (t) => {
  const speed = await reporter("playwright-speed-reporter.mjs");
  speed.onBegin({ rootDir: "/repo/e2e" });
  const checkout = {
    location: { file: "/repo/e2e/checkout/pay.spec.ts" },
    titlePath: () => [
      "",
      "chromium",
      "checkout/pay.spec.ts",
      "Checkout",
      "a customer buys a mug",
    ],
  };

  const lines = printed(t, () => {
    speed.onTestEnd(checkout, { status: "passed", duration: 1234.56 });
    speed.onTestEnd(checkout, { status: "skipped", duration: 0 });
  });

  assert.deepEqual(lines, [
    "test_ms 1234.6 checkout/pay.spec.ts > Checkout > a customer buys a mug",
  ]);
  assert.equal(speed.printsToStdio(), true);
});
