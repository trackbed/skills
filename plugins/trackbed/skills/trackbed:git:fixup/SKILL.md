---
name: trackbed:git:fixup
description: Intelligently fixup unstaged changes into existing commits on the current branch. Maps each changed file to its most recent commit, validates (build/test/lint), creates fixup commits, and autosquashes.
argument-hint: "[--skip-tests|--skip-build|--skip-lint|--skip-all] [--no-confirm] [--base=<branch>] [instructions]"
disable-model-invocation: true
user-invocable: true
---

# Fixup Changes

Intelligently fixup unstaged changes into existing commits on the current branch, with validation.

Before any stack rewrite or restack, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/shared/git/references/stack-rewrite-safety.md` and use `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/scripts/git-rewrite/stack-publication.py` to capture original leases before fetching or editing history. Resolve `STACK_REMOTE` under that contract. After the existing other-workspace confirmation, run its preparation step before rewriting. Keep the snapshot through validation and any separate publication confirmation; publish only through its frozen atomic command. Never refresh leases during this operation.

## When Not to Use

- The branch has no commits ahead of base (nothing to fix up into) — make a normal commit instead.
- You are on a detached HEAD, or on the base branch itself.
- The branch is shared and others have built on its current commits — the autosquash rebase rewrites history and will disrupt them; coordinate first or make a normal commit.

## Workflow

Run each packaged command from the current repository. Pass arguments as individual shell-quoted values, and substitute recorded values in each fresh invocation. Parse the helper result as JSON and never source it as shell code. A missing or malformed result stops the workflow. On `status: error`, report `message` and any command diagnostics, then follow the applicable recovery below. The shared shell library lives at `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/scripts/lib/shell-helpers.sh`.

### Step 0: Check for Custom Instructions

Before proceeding with the workflow, check if the user provided additional instructions after the command:

1. **Parse arguments and instructions** — If the user wrote `$trackbed:git:fixup <something>`:
   - Extract known flags (`--skip-tests`, `--skip-build`, `--skip-lint`, `--skip-all`, `--no-confirm`, `--base=<branch>`)
   - If `--base=<branch>` is present, set `BASE_BRANCH_OVERRIDE=<branch>`
   - Any remaining text after flags is treated as **custom instructions**

2. **Apply custom instructions throughout** — If the user provided instructions, keep them in mind when:
   - Deciding which files to include/exclude from the fixup
   - Handling validation failures or edge cases
   - Creating fixup commit groupings
   - Presenting options to the user
   - Any other decision points in the workflow

**Examples of custom instructions:**

- "Only process backend files" → Filter to files in the backend directory
- "Skip the frontend changes for now" → Exclude files in the frontend directory
- "Group all test file changes together" → Create a single fixup for test files
- "Be quick, I've already validated" → Implies --skip-all behavior

### Step 1: Validate Prerequisites

1. **Resolve base branch:**

   Synced base/diff scope contract (keep aligned across base-aware and diff-aware skills): use the shared resolve-base.sh script for base refs; use the shared collect-review-diff.sh script for unified changed-file scope; canonical base priority is explicit --base, PR target branch, repository trackbed.baseBranch, CONDUCTOR_DEFAULT_BRANCH, then origin/HEAD, origin/main, or origin/master, and canonical diff scope is committed PR diff from MERGE_BASE...HEAD plus staged, unstaged, and untracked paths.

   Use the shared plugin script. The `--base=<branch>` option sets `BASE_BRANCH_OVERRIDE`; otherwise let the script resolve the PR target branch, repository/Conductor configuration, and remote default fallback chain.

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" base "$BASE_BRANCH_OVERRIDE"`. Omit the optional argument when no base override was supplied.

   Record `base.base_ref`, `base.base_branch`, and `base.merge_base` as `BASE_REF`, `BASE_BRANCH`, and `MERGE_BASE`.

2. **Check branch rewrite safety:**

   Confirm `HEAD` is attached to a feature branch before any history-rewriting work:

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" branch "$BASE_BRANCH"`

   Also stop when the current branch is `main`, `master`, the repository's configured `trackbed.baseBranch`, a valid Conductor default, the branch named by `origin/HEAD`, or another protected workbench/production branch named in repository instructions, even if an explicit `--base` points elsewhere. A production branch must not become a rewriteable feature branch just because the chosen workbench is `development`.

   The helper also checks whether the upstream contains commits absent from local HEAD.

   If the branch helper returns `status: confirmation_required`, show its `message` and treat it as a stop-and-confirm moment: ask whether collaborators are coordinated and whether to proceed with rewriting local branch history. Under `--no-confirm`, abort instead of asking.

3. **Check for staged changes:**

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" staged`

   If `output` lists staged changes, ask the user whether to:
   - Include them with the other changes (they'll be fixed up too)
   - Abort so user can handle them separately

   Under `--no-confirm`, include staged changes automatically (the most common intent for an unattended run).

   If including staged changes, unstage them first (`git reset HEAD <files>`) so they flow through the normal mapping process.

4. **Check for unstaged and untracked changes:**

   Detect tracked changes (with rename detection) and untracked files separately — `git diff` alone omits untracked files:

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" changes` returns separate `tracked` (status and paths, including both rename paths) and `untracked` fields.

   Untracked files have no commit that touched them, so they are always orphans (Step 3b) — they cannot be fixed up.

   If there is nothing to process (no tracked changes, no untracked files, and no staged changes being included), inform the user and exit.

5. **Check branch has commits ahead of base:**

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" log "$BASE_REF"`

   If no commits, inform user this command requires existing commits to fixup into.

6. **Check for merge commits on the branch:**

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" merges "$BASE_REF"`

   If non-empty, stop and confirm with the user before proceeding: the autosquash rebase in Step 5 (`GIT_SEQUENCE_EDITOR=true git rebase -i --autosquash`) silently linearizes merge commits, rewriting the branch topology. Under `--no-confirm`, abort. (Preserving merges via `--rebase-merges` is out of scope for this skill.)

7. **Check for leftover fixup commits:**

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" fixups "$BASE_REF"`

   Pre-existing `fixup!` commits usually mean a prior run created fixups but did not finish the autosquash rebase. Ask the user whether to resume the autosquash now (skip to Step 5) or abort so they can inspect. Under `--no-confirm`, resume the autosquash.

8. **Detect stack membership:**

   `bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" stack`

   The helper calls `resolve-stack-membership.sh`. Record `membership` and `number` as `STACK_MEMBERSHIP` and `STACK_NUMBER`. Record `cli_available` and `cli_supported` as `STACK_CLI_AVAILABLE` and `STACK_CLI_SUPPORTED` for the shared stack-checkout rules. Route the `membership` field explicitly:
   - `local`: set `IN_STACK=true`. The autosquash in Step 5 rewrites this branch's history, so Step 7 must restack the branches above it.
   - `none`: set `IN_STACK=false`.
   - `remote`: stop before creating commits. The PR is stacked on GitHub but not tracked locally. Follow `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/shared/git/references/stack-checkout.md`: require a positive `number`, import from a clean working tree, restore the recorded entry branch, and revalidate membership before retrying on that branch.

   Authentication, API, parsing, and unexpected `gh stack view` failures stop the workflow. Never interpret them as “not stacked.”

### Step 2: Run Validations

Before creating any commits, validate the changes won't break the build.

Find the correct commands in the project's `AGENTS.md`, `CLAUDE.md`, or equivalent instruction files for:

- Building the project
- Running tests (unit tests, integration tests)
- Linting and formatting checks

Run validations **scoped to the changed files**:

- Identify which files changed and their type (backend, frontend, tests)
- Run build for affected projects
- Run tests related to the changed files (not full test suite)
- Run lint/format checks on changed files

**Use check-only commands** (e.g., `lint` not `lint --fix`, `format:check` not `format`) to avoid modifying files mid-workflow.

**If validation finds issues**, ask the user:

- **Fix and continue** - Apply fixes (run auto-fix commands), then re-validate and continue. The fixes become part of the unstaged changes to fixup.
- **Continue anyway** - Proceed despite issues (user takes responsibility)
- **Abort** - Stop and let user fix manually

Under `--no-confirm`, abort on validation failure — never rewrite history over failing checks unattended.

Do NOT silently proceed with validation failures.

### Step 3: Map Changes to Commits

For each changed file (modified, deleted, or renamed), find which commit on the branch most recently touched it:

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" target "$BASE_REF" "<file_path>"`

Take the first (most recent) commit from the output as the target for that file.

**Note:** Deleted files work the same way - they get fixed up into the commit that originally added/modified them. If a file was added and is now being deleted, the fixup will remove it from that commit entirely (as if it was never added).

**Renamed files:** Map using the file's pre-rename (old) path from `git diff --name-status -M`, since the new path has no history yet. The rename targets whichever commit last touched the original path. If only the new path is known, treat it as an orphan.

**Untracked files:** These have no matching commit and are always listed under orphans below.

Create a mapping and **present everything in one view**:

```text
Fixup Plan (base: $BASE_BRANCH):

Matched files:
  → abc1234 "Add feature X"
    - src/file1.ts (modified)
    - src/helper.ts (deleted)
  → def5678 "Fix bug Y"
    - src/file3.ts (modified)

⚠ Orphan files (no matching commit):
  - src/newfile.ts
  - src/unrelated.ts

These orphan files were not modified by any commit on this branch.
They cannot be fixed up and will need a separate commit.
```

### Step 3b: Handle Orphan Files

If orphan files exist, ask the user to decide:

**Why this happens:**

- New / untracked file that should be a separate commit
- File from a different feature that was accidentally modified
- File that was reverted and re-modified

**Options:**

1. **Create separate commit** - Ask for commit message, create new commit for these files
2. **Skip these files** - Leave them unstaged, proceed with fixups only
3. **Abort** - Don't proceed, let user investigate

When `--no-confirm` is set, orphan files are automatically skipped.

### Step 4: Create Fixup Commits

For each target commit, stage the relevant files and create a fixup commit:

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" commit "$TARGET_COMMIT" <paths...>` with each path quoted separately.

### Step 5: Autosquash Rebase

Run an autosquash rebase to squash fixup commits into their targets. Use the branch fork point (merge-base) so this rewrites only branch commits and does not pull newer base-branch commits into the feature branch:

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" autosquash "$MERGE_BASE"`

If the rebase succeeds, proceed to Step 6.

If the rebase fails, inspect the Git diagnostic and follow the rebase recovery below when Git started an autosquash.

### Step 6: Update REVIEW_OVERVIEW.md (if present)

Find the report where `trackbed:pr:code-review` writes it: the Conductor workspace's Git-ignored `.context/` when the shared helper confirms one, and the project root otherwise.

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" report-dir`. Record `output` as `REPORT_DIR`.

If `REVIEW_OVERVIEW.md` exists in `REPORT_DIR`:

1. **Update commit hashes** — For each finding that was addressed, update its `**Commit:**` field with the short hash of the commit containing the fix
2. **Do not commit this file** — `REVIEW_OVERVIEW.md` is a working document for tracking review responses; it should never be committed

### Step 7: Report Results

Show the final commit log:

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" log "$BASE_REF"`

Confirm success and show any remaining unstaged/untracked files.

**Remind user:** If this branch was already pushed, the remote branch must be updated manually with the repository's history-rewrite policy after the user confirms that collaborators are coordinated.

**If `IN_STACK=true`:** the rewritten history orphans every branch stacked above this one. Restack the local branches before reporting success:

`bash "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/skills/trackbed:git:fixup/scripts/fixup.sh" restack` runs `gh stack rebase --upstack --no-trunk`.

Do not run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/scripts/git-rewrite/stack-publication.py" publish --state "$STACK_PUBLICATION_STATE"` automatically. After the user confirms that collaborators are coordinated and the repository's history-rewrite policy permits publication, tell them to run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/scripts/git-rewrite/stack-publication.py" publish --state "$STACK_PUBLICATION_STATE"` manually; it updates every stack branch with `--force-with-lease --atomic`.

## Error Handling

### Git lock file exists

`.git/index.lock` may be stale, or it may be held by a running git process — deleting it while a process is active can corrupt the index. Do not remove it blindly:

1. Confirm no git operation is in progress (active commit/rebase/merge, IDE git extension, file watcher).
2. Only once you have confirmed none are active, ask the user before deleting `.git/index.lock`, then retry once. Under `--no-confirm`, abort instead of deleting — never remove a lock file unattended (consistent with never rewriting history over failing checks unattended).
3. If it persists, stop and ask the user to close other git processes (VS Code, IDE extensions, file watchers, etc.).

### Validation failures

Handle them as Step 2 describes: report the specific failures, then ask whether to fix and continue, continue anyway, or abort.

### Rebase conflicts

If the rebase fails mid-way due to conflicts:

1. **Confirm a conflict:** Check the Git diagnostic and the rebase state. If Git refused before starting the rebase, report the refusal and stop.

2. **Abort automatically:** Run `git rebase --abort` to restore the branch to its pre-rebase state.

3. **Inform user clearly:**

   > "Rebase failed due to conflicts between fixup changes and target commit."
   >
   > "The branch has been restored to its pre-rebase state."
   >
   > "**Your fixup commits are NOT lost** - they still exist on the branch."

4. **Provide resolution options:**
   - **Retry manually:** User can run `git rebase -i --autosquash "$MERGE_BASE"` and resolve conflicts themselves
   - **Abandon fixups:** User can remove the fixup commits with `git reset HEAD~N` (where N = number of fixup commits created)
   - **Re-run this skill:** A subsequent run detects the leftover `fixup!` commits in Step 1 and offers to resume the autosquash, instead of finding no unstaged changes and silently exiting

## Options

**Arguments:** `$ARGUMENTS`

**Flags:**

- `--skip-tests` - Skip running tests (use when you've already validated)
- `--skip-build` - Skip build validation
- `--skip-lint` - Skip lint/format validation
- `--skip-all` - Skip all validations
- `--no-confirm` - Skip confirmation prompts. Defaults: staged changes are included, orphan files are skipped, validation failures abort, merge commits on the branch abort, stale lock files abort, and leftover fixup commits are autosquashed.
- `--base=<branch>` - Override the resolved base branch

**Custom Instructions:** Any text after the command (and flags) is treated as custom instructions that influence the workflow. These instructions are applied contextually throughout the process.

## Examples

- Standard usage: `$trackbed:git:fixup`
- Skip all validations: `$trackbed:git:fixup --skip-all`
- Skip tests only: `$trackbed:git:fixup --skip-tests`
- Use a specific base: `$trackbed:git:fixup --base=develop`
- Run unattended: `$trackbed:git:fixup --skip-all --no-confirm`
- Limit scope: `$trackbed:git:fixup Only process the API controller changes`
- Focus validation: `$trackbed:git:fixup --skip-tests Focus on the frontend, ignore backend files`

## Notes

- Base branch is resolved by the shared script from `--base=<branch>`, PR target branch metadata, repository/Conductor configuration, then the remote default fallback chain
- If base resolution fails, use `--base=<branch>` to specify explicitly
- Handles modified, deleted, and renamed files; untracked (new) files are surfaced as orphans, not fixed up
- Staged changes prompt for handling before proceeding (included automatically under `--no-confirm`)
- Orphan files (not touched by branch) require user decision or are skipped with `--no-confirm`
- Autosquash rebase uses merge-base with the base branch, so fixup does not implicitly rebase onto the latest base tip
- After rebase, a pushed branch needs a manual remote update after collaborator coordination; for a GitHub stack, restack locally with `gh stack rebase --upstack --no-trunk`, then tell the user to run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.3.0/scripts/git-rewrite/stack-publication.py" publish --state "$STACK_PUBLICATION_STATE"` once publication is authorized
- Validation commands are project-specific - refer to `AGENTS.md`, `CLAUDE.md`, or equivalent instruction files
- If `REVIEW_OVERVIEW.md` exists in the report directory (`.context/` in a Conductor workspace, otherwise the project root), this skill updates its `**Commit:**` fields in place (never committing the file); otherwise that step is skipped
