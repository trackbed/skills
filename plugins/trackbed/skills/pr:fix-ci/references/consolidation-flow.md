# Consolidation Phase (Step 11)

**Skip this step if:** `--fixup` mode was used, or `--no-consolidate` flag is set.

When all CI checks pass and no unaddressed feedback remains, offer to consolidate the `[FIX PIPELINE]` commits into the original branch commits.

If `AUTO_MODE=true`, do not offer "Keep separate". Before any automated rebase, confirm one of these is true:

- The branch is not shared.
- The user explicitly confirmed collaborators are coordinated for a history rewrite.

If neither can be confirmed safely, stop with `MISSING REQUIREMENT: automated consolidation rewrites history; confirm collaborator coordination or rerun with --no-consolidate`. Do not rebase, force-push, or silently preserve separate fix commits.

For stacks, run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/scripts/lib/git_operations.py"` in the current worktree. On any nonzero exit, stop and report its message. Then capture and prepare a fresh frozen snapshot under `stack-rewrite-safety.md` before this phase's fetches or history edits, after the existing cross-worktree confirmation. Never reuse a snapshot from an earlier published iteration.

Before any fetch or rewrite in this phase, capture the single-branch publication precondition below when `IN_STACK=false`. Keep these values unchanged through the push, including after later fetches; never refresh the lease to make a rejected push succeed. A lookup failure, absent remote branch, ambiguous response, or `origin` with several push URLs stops before rewriting.

## Step 11.1: Detect [FIX PIPELINE] Commits

Choose a new snapshot path `$REWRITE_STATE` in private scratch space outside the worktree. Run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" prepare --mode consolidation --state "$REWRITE_STATE"`. In a stack, append `--stack-state "$STACK_PUBLICATION_STATE"` with the prepared stack snapshot. The helper captures the single-branch lease (when applicable), fetches the actual PR target, and lists `fix_commits` on the branch.

Each helper call returns one JSON object. On `status: stopped` or a nonzero exit, report its `message` and any `detail`, and stop the rewrite. Retain the snapshot for recovery. Never evaluate helper output as shell code.

If `fix_commits` is empty, skip to success exit.

## Step 11.2: Choose Consolidation Mode

If `AUTO_MODE=true`, apply the pre-rebase safety gate above, then select **Automated** and continue with Steps 11.3-11.5, then 11.7-11.8. Do not prompt and do not keep `[FIX PIPELINE]` commits separate as an automatic fallback.

Otherwise, present the user with a summary and options:

```
CI checks passed! Found N [FIX PIPELINE] commits:

  abc1234 [FIX PIPELINE] Fix lint errors in user-service.ts
  def5678 [FIX PIPELINE] Add missing test assertion
  ghi9012 [FIX PIPELINE] Update dependency version

How would you like to handle these commits?

Options:
  1. Automated - Consolidate automatically (rewrites history, requires force push)
  2. Interactive - Open rebase editor to manually arrange commits (requires terminal)
  3. Keep separate - Leave as-is (can squash-merge the PR later)
```

If the branch is shared, only offer options 1 or 2 after the user explicitly confirms collaborators are coordinated for a history rewrite. Otherwise steer them to option 3.

**If user selects "Keep separate":**

```
Keeping [FIX PIPELINE] commits as separate commits.

Tip: When merging the PR, consider using "Squash and merge" to combine all commits.
Alternatively, run $trackbed:git:recreate-commits to rewrite the branch later.
```

Exit successfully.

**If user selects "Automated":** Continue with Steps 11.3–11.5, then 11.7–11.8.

**If user selects "Interactive":** Skip to Step 11.6, then 11.7–11.8.

> **Note:** Interactive mode opens a text editor and requires a terminal environment. It won't work in non-interactive contexts like automated pipelines or some IDE integrations.

## Steps 11.3–11.5: Execute Rebase (Automated)

Run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" consolidation --state "$REWRITE_STATE"`. The helper maps each `[FIX PIPELINE]` commit to the newest original commit touching the first file with a match, generates the rebase sequence, and executes it. Original commits retain their order. Fixes with no target are picked at the end.

If consolidation stops after aborting a conflict, offer interactive rebase, squash-merge, or `$trackbed:git:recreate-commits`. Exit without force-pushing.

## Step 11.6: Execute Rebase (Interactive)

In a terminal, run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" consolidation --state "$REWRITE_STATE" --interactive` to open the rebase editor. The user can move `[FIX PIPELINE]` commits next to their targets and change `pick` to `fixup` or `squash`. Git applies the sequence after the user saves and closes the editor.

## Step 11.7: Force Push

After successful rebase, confirm one of these is true before pushing:

- The branch is not shared.
- The user explicitly confirmed collaborators are coordinated for a history rewrite.

If neither is true, stop here. Keep the rebased result local and tell the user not to push it yet. Under `--manual`, recommend either coordinating first or resetting back to the pre-consolidation state and choosing "Keep separate". In `AUTO_MODE`, stop with `MISSING REQUIREMENT` instead of recommending "Keep separate".

If one of those conditions is true, run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" publish --state "$REWRITE_STATE"`. The helper restacks locally before handing off stack publication, or pushes the single branch with the frozen lease.

`IN_STACK` was resolved in the parent skill before the loop. A stack consolidation rewrites history under the branches above it, so the stack path restacks locally first and pushes only after that succeeds. Never force-push the rewritten parent branch before the stack-wide atomic push.

## Step 11.8: Confirm Success

```
Successfully consolidated [FIX PIPELINE] commits!

Updated commit history:
  abc1234 Original feature implementation (now includes pipeline fixes)
  def5678 Add tests (now includes pipeline fixes)

The [FIX PIPELINE] changes have been absorbed into the original commits.
```
