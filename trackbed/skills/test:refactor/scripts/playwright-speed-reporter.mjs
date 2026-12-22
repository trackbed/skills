// Playwright reporter that prints what each test costs, in the line format of
// vitest-speed-reporter.mjs:
//
//   test_ms <ms> <file> > <describe titles and test title>
//
// test_ms includes the test's beforeEach, afterEach, and test-scoped fixtures. It prints no file_ms:
// what a Playwright file costs is paid by `webServer` and worker fixtures, which are not split out
// per file. Skipped tests are left out. File paths are relative to the config's rootDir.
//
// Adapted from marekkirejczyk/skills: skills/refactor-tests/scripts/playwright-speed-reporter.mjs
// at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. Upstream license: MIT, Copyright (c) 2026
// Marek Kirejczyk. Full notice: ../references/marekkirejczyk-skills-LICENSE.
import { relative } from "node:path";

/**
 * The parts of Playwright's reporter types that this file reads. The project under test supplies
 * Playwright, so its types cannot be imported here.
 *
 * @typedef {{ rootDir: string }} FullConfig
 * @typedef {{ location: { file: string }, titlePath(): string[] }} TestCase
 * @typedef {{ status: string, duration: number }} TestResult
 */

export default class PlaywrightSpeedReporter {
  rootDir = "";

  /** @param {FullConfig} config */
  onBegin(config) {
    this.rootDir = config.rootDir;
  }

  /** @param {TestCase} test @param {TestResult} result */
  onTestEnd(test, result) {
    if (result.status === "skipped") return;
    const file = relative(this.rootDir, test.location.file);
    // titlePath() is [root, project, file, ...describes, title].
    const titlesBelowFile = test.titlePath().slice(3);
    console.log(
      `test_ms ${result.duration.toFixed(1)} ${file} > ${titlesBelowFile.join(" > ")}`,
    );
  }

  printsToStdio() {
    return true;
  }
}
