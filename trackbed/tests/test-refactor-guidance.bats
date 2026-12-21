#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
}

SKILL="skills/test:refactor/SKILL.md"
REFERENCES="skills/test:refactor/references"

@test "test refactor is user-only, edits the working tree, and never commits or publishes" {
  assert_required_text "$SKILL" "name: test:refactor"
  assert_required_text "$SKILL" 'argument-hint: "[<file-or-folder>... | <class-or-function> | changed [--base <ref>]]"'
  assert_required_text "$SKILL" "disable-model-invocation: true"
  assert_required_text "$SKILL" "It leaves every change in the working tree: it never commits, pushes, or edits a Pull Request."
  assert_required_text "$SKILL" "It never adds a dependency, a test framework, or a browser test to a project that has none."
  assert_required_text "$SKILL" "Close by saying that the changes are uncommitted"
}

@test "test refactor and test audit route to each other" {
  local audit="skills/test:audit/SKILL.md"

  assert_required_text "$SKILL" "including trackbed:test:audit findings. Not for a read-only audit (trackbed:test:audit)"
  assert_required_text "$SKILL" "a REMOVE or CONSOLIDATE finding enters push down and still needs its removal proof"
  assert_required_text "$audit" "editing or pruning tests (use trackbed:test:refactor)"
  assert_required_text "$audit" '`trackbed:test:refactor` applies findings to a scope with removal proofs'
}

@test "test refactor detects the project's runner instead of assuming one stack" {
  assert_required_text "$SKILL" 'the way `trackbed:verify:run` does: instruction files, then CI configuration, then the project type'"'"'s defaults'
  assert_required_text "$SKILL" "Where they set a testing standard that conflicts with a rule in this skill, the repository wins"
  assert_required_text "$SKILL" "If it would reach a real external service, deploy, publish, or write outside the repository and temporary directories, stop and ask."
  assert_absent_text "$SKILL" "pnpm"
  assert_required_text "$REFERENCES/runners.md" "Never add a dependency or change the project's configuration to get one of these features"
  assert_required_text "$REFERENCES/runners.md" "leave out a flag it does not list"
}

@test "test refactor never adds the first browser test" {
  assert_required_text "$SKILL" "**No browser tests, no new browser tests.**"
  assert_required_text "$SKILL" 'leave `references/browser.md` unread. A case only a browser could prove goes in the report as untested.'
  assert_required_text "$REFERENCES/browser.md" "**Never add the first browser test to a project**"
}

@test "test refactor pushes tests down and proves every move or removal" {
  assert_required_text "$REFERENCES/push-down.md" "| Level | Stays at this level | Moves down |"
  assert_required_text "$REFERENCES/push-down.md" "Run the named covering test without the original test"
  assert_required_text "$REFERENCES/push-down.md" "The named covering test must fail on that assertion."
  assert_required_text "$REFERENCES/push-down.md" "keep it reachable through its module's real interface"
  assert_required_text "$REFERENCES/push-down.md" "Do not build a missing harness"
  assert_required_text "$SKILL" "**Order the rounds:** push down first, then the type rules and missing cases, then the speed fixes."
}

@test "test refactor works in green rounds and pins bugs instead of fixing them" {
  assert_required_text "$REFERENCES/refactoring.md" "Work in **rounds**: one change at a time, green before the next."
  assert_required_text "$REFERENCES/refactoring.md" "Restore the saved copies, delete the files it created, and take a smaller step."
  assert_required_text "$REFERENCES/refactoring.md" "Before skipping it, run the correct-behaviour test once and confirm it fails"
  assert_required_text "$REFERENCES/refactoring.md" "A type-only matcher, such as \`expect.any(String)\`"
  assert_required_text "$SKILL" "A failing test in scope stops the run"
  assert_required_text "$SKILL" "each test file in scope passes when run alone"
}

@test "test refactor budgets speed by CPU time and names what it cannot measure" {
  local speed="$REFERENCES/speed.md"
  assert_required_text "$speed" 'set `budget_ms` to 100 for categories that need fresh real state'
  assert_required_text "$speed" "Otherwise pass just the initial report."
  assert_required_text "$REFERENCES/runners.md" "escape metacharacters in the test name first"
  assert_required_text "$REFERENCES/runners.md" "'-Djunit.jupiter.testmethod.order.default=org.junit.jupiter.api.MethodOrderer\$Random'"
  assert_required_text "$REFERENCES/runners.md" "'-Djunit.jupiter.testclass.order.default=org.junit.jupiter.api.ClassOrderer\$Random'"

  assert_required_text "$speed" "the full suite's CPU time (user + system) rises by no more than 25% against the baseline"
  assert_required_text "$speed" "multiply the new test count by the setup cost per test"
  assert_required_text "$speed" "the report names its per-test and per-file costs as not measured"
  assert_required_text "$speed" 'python3 <skill-dir>/scripts/speed-table.py --files <tmp>/pass.log'
  assert_required_text "$REFERENCES/runners.md" "--reporter=<skill-dir>/scripts/vitest-speed-reporter.mjs"
  assert_required_text "$REFERENCES/runners.md" "--reporter=<skill-dir>/scripts/playwright-speed-reporter.mjs"
  assert_required_text "$REFERENCES/runners.md" "-o junit_family=xunit1 --junitxml=<tmp>/pass.xml"
}

@test "test refactor keeps the upstream notice beside every adapted file" {
  local file
  for file in pure-functions.md services.md route-handlers.md round-trips.md browser.md push-down.md refactoring.md speed.md; do
    assert_required_text "$REFERENCES/$file" "MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE."
  done
  for file in vitest-speed-reporter.mjs playwright-speed-reporter.mjs speed-table.py; do
    assert_required_text "skills/test:refactor/scripts/$file" "Full notice"
  done
  assert_required_text "$REFERENCES/marekkirejczyk-skills-LICENSE" "Copyright (c) 2026 Marek Kirejczyk"
}
