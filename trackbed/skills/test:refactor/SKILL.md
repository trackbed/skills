---
name: test:refactor
description: "Refactors the tests of a file, class, path, or branch to a written standard per test type without changing behavior: moves each test to the fastest level that proves it, proves each removal, pins bugs found, and keeps tests within speed budgets. Use to fix weak, slow, or misplaced tests, including trackbed:test:audit findings. Not for a read-only audit (trackbed:test:audit), production-code cleanup (trackbed:code:refactor-pass), or PR coverage review."
trackbed-summary: "Rewrite a file's, path's, or branch's tests to a standard per test type: move each to its fastest level, prove each removal, and keep within speed budgets."
argument-hint: "[<file-or-folder>... | <class-or-function> | changed [--base <ref>]]"
disable-model-invocation: true
user-invocable: true
---

# Refactor Tests

Bring the tests in a scope up to the standard for their test type, without changing what the code under test does. Move each test to the fastest level that can prove it, prove every removal, cover every case, and keep the suite within its speed budgets.

**Arguments:** "$ARGUMENTS"

This skill edits tests and, where a rule calls for it, production code whose behavior stays the same. It leaves every change in the working tree: it never commits, pushes, or edits a Pull Request. It never adds a dependency, a test framework, or a browser test to a project that has none.

## 1. Parse Scope

Accept exactly one scope:

- **Paths:** one or more files or folders in the working tree. For a test file, the scope is its tests and the code they exercise. For production code, it is that code and every test that exercises it.
- **A class, module, or function name:** find its definition. The scope is that code and every test that exercises it. When the name matches more than one definition, ask which one.
- **`changed`:** the tests and production code the branch added or modified, including uncommitted files. `--base <ref>` sets the base.
- **No argument:** the same as `changed`.

Initialize `SCOPE=changed` and `BASE_REF_ARG=""` before parsing. Reject `changed` combined with paths or a name, `--base` without `changed`, missing paths, and paths outside the working tree, and show the accepted shapes.

For `changed`, disclose that strict base resolution contacts the Git remote and may refresh remote-tracking refs and `FETCH_HEAD`, then collect the scope with the shared collector:

Synced base/diff scope contract (keep aligned across base-aware and diff-aware skills): use the shared resolve-base.sh script for base refs; use the shared collect-review-diff.sh script for unified changed-file scope; canonical base priority is explicit --base, PR target branch, repository trackbed.baseBranch, CONDUCTOR_DEFAULT_BRANCH, then origin/HEAD, origin/main, or origin/master, and canonical diff scope is committed PR diff from MERGE_BASE...HEAD plus staged, unstaged, and untracked paths.

```bash
COLLECT_ARGS=(--strict)
[ -n "${BASE_REF_ARG:-}" ] && COLLECT_ARGS+=(--base "$BASE_REF_ARG")

source "${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" || exit 1
collect_review_scope "${COLLECT_ARGS[@]}" || exit 1
```

Use the newline-delimited `CHANGED_FILES` as the changed candidate set, keep its test files and production source files, and do not recompute the diff. If nothing remains, report the resolved base and stop.

State the resolved scope before reading further. When files in scope have uncommitted changes, say that this run's edits will mix with them.

## 2. Discover the Test System

1. Read the repository's instructions and the nested instructions that govern the scope. Where they set a testing standard that conflicts with a rule in this skill, the repository wins; note each rule you did not apply and why.
2. Find the project's format, lint, type-check, and test commands the way `trackbed:verify:run` does: instruction files, then CI configuration, then the project type's defaults. Identify the test runner for each package in scope, and read its section of `references/runners.md`.
3. Before the first run, read what the test command runs: the package script or task target, the runner's configuration, and its global setup. If it would reach a real external service, deploy, publish, or write outside the repository and temporary directories, stop and ask.
4. Inventory every test in scope and every public function, method, and route of the production code in scope. Give each test one **test type** by what it runs, not by its file name:

   | Test type | Reference |
   | --- | --- |
   | Pure functions | `references/pure-functions.md` |
   | Services | `references/services.md` |
   | Route handlers | `references/route-handlers.md` |
   | Database round trips | `references/round-trips.md` |
   | Browser tests (a real browser, the whole app) | `references/browser.md` |
   | Other, such as component, CLI, contract, or snapshot tests | None: push down and speed apply, and a test that stays is left as written |

5. **No browser tests, no new browser tests.** When the project has no browser tests, write no browser test, even when a browser tool is installed, add no browser tool, configuration, or web server, and leave `references/browser.md` unread. A case only a browser could prove goes in the report as untested.

When the conversation holds a `trackbed:test:audit` report covering this scope, treat its findings as leads: a REMOVE or CONSOLIDATE finding enters push down and still needs its removal proof, a REPAIR finding enters the type's rules, and an INVESTIGATE finding stays unless this run proves otherwise.

## 3. Take the Baseline

1. Run the project's format check, lint, type check, and full test suite on the unchanged tree, through `trackbed:verify:run` when it is available. A failing test in scope stops the run: report it, because a refactor cannot tell its own breakage from that failure. Record a failure outside scope as pre-existing, and leave it out of later green checks.
2. Read `references/speed.md` and take its baseline: the suite's CPU time and test count, and the per-test and per-file table for each package in scope that has a timing source. Name each package whose runner has none.

## 4. Plan

1. **List the cases.** Read the reference for each test type in scope. For each public function, method, and route in scope, list every case its type's **Cases** section names, and map each case to a named test or mark it as a gap.
2. **Push down.** Read `references/push-down.md`. Give every test in scope that is not a pure-function test a one-line verdict: _stays_ (what only this level proves), _moves_ (to which level), or _removed_ (the test that covers it). A move or removal still needs its proof when you make it.
3. **Order the rounds:** push down first, then the type rules and missing cases, then the speed fixes. A setup fix that a split's price calls for comes before that split. Polish each test only once it is at its final level.

## 5. Refactor in Rounds

Read `references/refactoring.md` before the first round, and follow its rounds, semantics, splitting, assertion, and pin-then-skip rules. In short:

- Make one change per round, save the touched files first, and run lint, the type check, and the focused tests after it. Green means the next round; red means restore the saved files and take a smaller step.
- Move or remove a test only after its removal proof: exclude the original test, temporarily break the behavior, confirm the named covering test fails for that reason, and revert the break.
- Extract a pure function only where the code holds a real decision, and keep it reachable through its module's real interface.
- Pin a bug found during the refactor with a test of today's behavior, next to a skipped failing test of the correct behavior. Never fix it in this run.
- Price a round that splits tests or adds fresh state before making it, and fix slow setup in the order `references/speed.md` gives.
- Change and delete only tests in scope. Report out-of-scope duplicates and slow tests instead.

## 6. Confirm Done

The run is done when all of these hold:

1. **Written to the rules.** Every test in scope whose type has a reference follows every rule of that reference, with its naming and shape.
2. **Every case covered.** Every case listed in step 4 has a test of its own at the fastest level that can prove it, or is reported as a gap.
3. **Every test at its level.** Every test in scope outside pure functions has a verdict.
4. **Every cost within budget.** Tests, files, and the suite are within the budgets of `references/speed.md` when measured, or reported as over budget with a cause and a fix.
5. **Green every way.** The format check, lint, type check, and full suite pass, through `trackbed:verify:run` when it is available. The tests in scope also pass shuffled, and each test file in scope passes when run alone, with the commands in `references/runners.md`. Browser tests run as `references/browser.md` says. Where the runner cannot shuffle, say so.

Then measure speed again for the after tables.

## 7. Report

Reply inline; write no report file.

```markdown
# Test Refactor

Scope: {resolved scope} Runners: {runners} Tests: {before} → {after} Changes: uncommitted in the working tree

## Verdicts

- {test} — {stays: what only this level proves | moved to {level} as {new test} | removed: covered by {test}}

## Bugs pinned

- {bug}: pinned by {test}; correct behavior in skipped {test}

## Test speed

{category table per package, before and after}

Suite CPU time: {before} → {after} ({change}%). Tests: {before} → {after}.

{the ten slowest tests and files, before and after}

## Still open

- Over budget: {test or file}, {time}, {cause}, {fix}
- Gaps: {case with no test}
- Untested, browser only: {case only a browser could prove, in a project without browser tests}
- Outside scope: {duplicate or slow test} — {covering test or time}
- Not measured or not applied: {runner without a timing source, shuffle unavailable, repository rule override, missing harness}
```

Leave out an empty section. Close by saying that the changes are uncommitted, and that the `## Test speed` section can go into the Pull Request description.

## Error Handling

| Scenario | Action |
| --- | --- |
| No tests or production code in scope | Report the scope and the roots searched, then stop. |
| No test command found | Report the locations checked, then stop: a refactor cannot be proved without running tests. |
| A test in scope fails on the baseline | Report the failure and stop before editing. |
| A test stays red after a round's smaller step | Restore the round's files, report the change that could not be made safely, and move on to the next planned change. |
| The named covering test does not fail for the expected reason | The verdict is _stays_; report the named covering test as too weak to replace it. |
| The scope is too large for one pass | Finish the inventory, then refactor the slowest or weakest files first, and report the rest as not done. |
| The runner has no timing source | Measure the suite's CPU time only, and name the runner in the report. |
