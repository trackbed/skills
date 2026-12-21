# code:refactor-pass

Simplify working code before you merge. For suggestions without edits use `trackbed:code:refactor-opportunities`.

**What this changes:** Commits outstanding in-scope changes as a checkpoint, edits code, and commits each verified simplification separately. `--rewrite` replaces the implementation instead. `--dedupe` extracts duplicated logic into shared functions with new tests, and can edit files outside the scope that hold other copies.

## Before you run it

- The project's build, lint, and tests pass on the unchanged code. The pass stops when they fail or cannot run.
- For `--rewrite`, the conversation already holds a working implementation written in this session.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[scope ...]` | One or more files or directories to clean up. Without any, the scope is everything the current branch changed against its base branch, including uncommitted and untracked files. With `--dedupe`, the scope picks which duplicates to fix. |

## Options

| Option | Effect |
| --- | --- |
| `--rewrite` | Scrap the working implementation from this conversation and write it again from what was learned, after saving the earlier version on a throwaway branch or in a labeled stash. Cannot be combined with a scope. |
| `--dedupe` | Find logic the scope implements more than once and give each concept one tested function. Safe matches are extracted automatically. You decide how to handle differences. Accepts a scope. Cannot be combined with `--rewrite`. |

## Examples

```text
# Simplify everything the current branch changed
/trackbed:code:refactor-pass

# Simplify only these paths
/trackbed:code:refactor-pass src/billing/export.ts src/billing/format

# Redo the hacky solution from this conversation properly
/trackbed:code:refactor-pass --rewrite

# Remove the duplicates the current branch added, or only those in one directory
/trackbed:code:refactor-pass --dedupe
/trackbed:code:refactor-pass --dedupe src/billing
```

## What you get

- One commit per simplification, each made only after `trackbed:verify:run` passes with the tests unchanged. A change that fails a test, or leaves the code no clearer, is reverted.
- Before the first one, a checkpoint commit that holds any uncommitted changes in the scope exactly as they were.
- A `SIMPLICITY CHECK` line for each simplification, and a `NOTICED BUT NOT TOUCHING` line for anything outside the scope that it left alone. Review reports and plan files, such as `REVIEW_OVERVIEW.md` and `PR_PLAN_*.md`, are never touched.
- When nothing is worth changing, a message that the code is already clean, and no commits.
- With `--rewrite`, the command that restores the earlier version, and a new implementation that passes the same checks with the tests unchanged. If it fails them or is no clearer, the earlier version is restored.
- With `--dedupe`, one commit per duplicate removed. Each adds tests for the shared function, built from examples at every place that used a copy, before any of those places change. Existing tests stay unchanged unless you approve an edit. Choosing to leave copies separate or skipping a question leaves them untouched. The skill rechecks planned files after you answer and skips a group if it finds local edits or an existing file at a proposed new path.
- With `--dedupe`, a duplicate is extracted without asking only when every copy behaves the same on edge cases, errors, and side effects. It also must not touch money, auth and permissions, data migrations, or concurrency and locking. Type-only duplicates and cross-layer logic that cannot be shared as a pure function are report-only. Other cases that require approval come back as a numbered question listing the call sites, the exact differences, a proposed signature, and a recommendation: unify, keep the differences as options, or leave separate.
- With `--dedupe`, when the branch adds a second copy of existing code, the older copy is replaced too, even outside the scope, as long as that file has no uncommitted changes. Duplicates the scope does not touch are listed, not changed. A replaced helper that other packages import keeps its original behavior through a re-export or an adapter that supplies its defaults.
