# Fixup Commit Flow (Step 8b)

**Goal:** Amend existing branch commits instead of adding new commits, keeping history clean during iteration.

For stacks, run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/scripts/lib/git_operations.py"` in the current worktree. On any nonzero exit, stop and report its message. Then capture and prepare a fresh frozen snapshot under `stack-rewrite-safety.md` before this phase's fetches or history edits, after the existing cross-worktree confirmation. Never reuse a snapshot from an earlier published iteration.

Before any fetch or rewrite in this phase, capture the single-branch publication precondition below when `IN_STACK=false`. Keep these values unchanged through the push, including after later fetches; never refresh the lease to make a rejected push succeed. A lookup failure, absent remote branch, ambiguous response, or `origin` with several push URLs stops before rewriting.

Choose a new snapshot path `$REWRITE_STATE` in private scratch space outside the worktree for this iteration. Run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" prepare --mode fixup --state "$REWRITE_STATE"`. In a stack, append `--stack-state "$STACK_PUBLICATION_STATE"` with the prepared stack snapshot. The helper captures the single-branch lease (when applicable), fetches the actual PR target, and records its commit.

Each helper call returns one JSON object. On `status: stopped` or a nonzero exit, report its `message` and any `detail`, and stop the rewrite. Retain the snapshot for recovery. Never evaluate helper output as shell code.

## Steps 8b.1–8b.5: Create Fixup Commits and Autosquash

Run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" fixup --state "$REWRITE_STATE" --orphan-message "$ORPHAN_MESSAGE"`, using a descriptive commit message for files untouched by any branch commit. The helper maps staged, unstaged, and untracked files to the last branch commit that touched them, commits each group and any orphan files, then autosquashes from the fork point of the PR target.

On `status: fallback`, report the helper's warning. Use Step 8's regular commit mode for any remaining uncommitted changes, then continue to the publication gate. The fixup commits remain on the branch.

## Step 8b.6: Push with Force

After successful rebase (or fallback), confirm one of these is true before pushing:

- The branch is not shared.
- The user explicitly confirmed collaborators are coordinated for a history rewrite.

If neither is true, stop here. Keep the rebased result local, tell the user not to push it yet, and recommend either coordinating first or switching back to the default mode for visible iteration commits.

If one of those conditions is true, run `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/pr:fix-ci/scripts/rewrite.py" publish --state "$REWRITE_STATE"`. The helper restacks locally before handing off stack publication, or pushes the single branch with the frozen lease.

**Note:** `--force-with-lease` is required because the rebase rewrites history. The captured exact OID rejects an intervening remote push even after a fetch; keep collaborator coordination as a separate gate.

`IN_STACK` was resolved in the parent skill before the loop. A stack rewrite orphans the branches above it, so the stack path restacks locally first and pushes only after that succeeds. Never force-push the rewritten parent branch before the stack-wide atomic push.
