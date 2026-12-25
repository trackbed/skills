// Vitest reporter that prints what each test file and each test costs, one line each:
//
//   file_ms <ms> <file>
//   test_ms <ms> <file> > <full test name>
//
// file_ms runs from the first import to the end of the file's hooks, minus the tests' own time.
// test_ms includes the test's beforeEach and afterEach. Skipped tests are left out.
// Needs Vitest 3 or later (the TestModule reporter API).
//
// Adapted from marekkirejczyk/skills: skills/refactor-tests/scripts/speed-reporter.mjs
// at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. Upstream license: MIT, Copyright (c) 2026
// Marek Kirejczyk. Full notice: ../references/marekkirejczyk-skills-LICENSE.
import { relative } from "node:path";

/**
 * The parts of Vitest's reporter types that this file reads. The project under test supplies
 * Vitest, so its types cannot be imported here.
 *
 * @typedef {{ setupDuration: number, collectDuration: number, duration: number }} ModuleDiagnostic
 * @typedef {{ fullName: string, result(): { state: string }, diagnostic(): { duration: number } | undefined }} TestCase
 * @typedef {object} TestModule
 * @property {string} moduleId
 * @property {string} [relativeModuleId]
 * @property {{ config: { root: string } }} project
 * @property {{ allTests(): Iterable<TestCase> }} children
 * @property {() => ModuleDiagnostic} diagnostic
 */

export default class VitestSpeedReporter {
  /** @param {TestModule} testModule */
  onTestModuleEnd(testModule) {
    const { setupDuration, collectDuration, duration } =
      testModule.diagnostic();
    const tests = [...testModule.children.allTests()]
      .filter((test) => test.result().state !== "skipped")
      .map((test) => ({
        name: test.fullName,
        ms: test.diagnostic()?.duration ?? 0,
      }));
    const inTests = tests.reduce((sum, test) => sum + test.ms, 0);
    const fileMs =
      setupDuration + collectDuration + Math.max(0, duration - inTests);
    // relativeModuleId arrived in Vitest 4; Vitest 3 has only the absolute moduleId.
    const file =
      testModule.relativeModuleId ??
      relative(testModule.project.config.root, testModule.moduleId);
    console.log(`file_ms ${fileMs.toFixed(1)} ${file}`);
    for (const test of tests)
      console.log(`test_ms ${test.ms.toFixed(1)} ${file} > ${test.name}`);
  }
}
