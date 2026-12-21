# test:refactor

Rewrite the tests of a file, a class, a path, or your branch's changes to a written standard for each test type, without changing what the code does. Each test moves to the fastest level that can prove it, each move or removal is proved by breaking the behavior and seeing the named covering test fail without the original test, and the suite is kept within speed budgets. To find weak tests without changing them, use `trackbed:test:audit` first.

**What this changes:** Edits tests, and production code where a rule calls for it, such as extracting a pure function, without changing behavior. Leaves every change uncommitted in the working tree. Never adds dependencies, configuration, or a project's first browser test, and never commits, pushes, or edits a Pull Request. The `changed` comparison may refresh remote-tracking refs.

## Before you run it

The project needs a test command the skill can find in its instructions, its CI configuration, or its project type, and the tests in scope must pass before the run starts. Commit or stash unrelated work in the scope first, so the run's edits are easy to review.

Speed is measured per test for Vitest, Playwright, pytest, and runners that already write JUnit XML reports. Other runners get the suite's CPU time only.

## Arguments

| Argument | Meaning |
| --- | --- |
| `<file-or-folder>...` | Refactor the tests at these paths. For production code, refactor the tests that exercise it. |
| `<class-or-function>` | Refactor the tests of this class, module, or function. The skill asks when the name matches more than one definition. |
| `changed` | Refactor the tests and code your branch added or modified, including uncommitted files. This is the default. |

## Options

| Option | Effect |
| --- | --- |
| `--base <ref>` | With `changed`, compare against `<ref>` instead of the detected base branch. |

## Examples

```text
# Refactor the tests of one module
/trackbed:test:refactor src/billing/invoice.ts

# Refactor the tests of a class
/trackbed:test:refactor OrderService

# Refactor the tests this branch changed, compared with develop
/trackbed:test:refactor changed --base develop
```

## What you get

- The refactored tests in the working tree, each written to its type's rules, with one test per case.
- A `Test Refactor` reply with a verdict for every test: it stays, moved to a faster level, or was removed because another test covers it.
- Bugs found along the way, each pinned by a test of today's behavior next to a skipped test of the correct behavior. The skill does not fix them.
- A `Test speed` section: per-category tables, suite CPU time, and the slowest tests and files, before and after. You can paste it into a Pull Request description.
- What is still open: tests over budget with their cause, cases with no test, and duplicates or slow tests outside the scope.
