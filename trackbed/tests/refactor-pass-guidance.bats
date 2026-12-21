#!/usr/bin/env bats

PROTECTED_REGISTRY="hooks/confirm-review-artifacts.txt"

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
}

@test "dedupe mode loads its reference and keeps the default mode's safety contract" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local reference="skills/code:refactor-pass/references/dedupe-mode.md"

  assert_required_contracts_registered refactor-pass-dedupe-safety
  assert_required_text "$skill" 'argument-hint: "[scope ... | --rewrite | --dedupe [scope ...]]"'
  assert_required_text "$skill" 'read `references/dedupe-mode.md` and follow it in place of default-mode discovery'
  assert_required_text "$reference" "Chesterton's Fence pre-flight, and steps 3 and 4 of the Simplification Loop"
  assert_text_order "$reference" "## Phase 1: extract the safe clusters" "## Phase 2: ask about the rest"
  assert_text_order "$reference" "**Report only:**" "**Ask:**"
  assert_text_order "$reference" "**Ask:**" "**Reuse:**"
  assert_text_order "$reference" "Complete the path checks" "3. Write the shared function's tests"
  assert_text_order "$reference" "Before waiting, record the current HEAD" "Wait for the user's choices"
  assert_text_order "$reference" "3. Write the shared function's tests, then the function" "4. Move every call site to the shared function"
}

@test "duplication findings route to dedupe mode" {
  assert_required_text "skills/code:refactor-opportunities/SKILL.md" 'offer `/trackbed:code:refactor-pass --dedupe` on the files that hold the copies'
  python3 - "skills/workflow:suggest-next/references/artifact-stages.json" <<'PY'
import json, sys
table = json.load(open(sys.argv[1], encoding="utf-8"))
entry = next(item for item in table["artifacts"] if item["id"] == "codebase-audit-report")
step = next(step for step in entry["next"] if step["skill"] == "code:refactor-pass" and step.get("args") == "--dedupe")
assert "branch changes" in step["when"] and "pass its source files" in step["when"], step
PY
}

@test "refactor pass discovers AI slop by default" {
  local skill="skills/code:refactor-pass/SKILL.md"

  test -f "$skill"
  test ! -e "skills/kramme:code:cleanup-ai/SKILL.md"
  grep -qF "Default mode includes AI-slop review without a separate flag." "$skill"
  grep -qF "Rewrite mode skips this discovery step" "$skill"
  grep -qF 'Launch `trackbed:deslop-reviewer` in code review mode against `REFACTOR_SCOPE_PATHS`.' "$skill"
  grep -qF "Treat every reported slop finding as a candidate, not an instruction." "$skill"
}

@test "default scope uses the canonical review diff collector" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "Synced base/diff scope contract (keep aligned across base-aware and diff-aware skills)" "$skill"
  grep -qF 'source "${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" || exit 1' "$skill"
  grep -qF 'collect_review_scope --strict || exit 1' "$skill"
  grep -qF 'newline-delimited `CHANGED_FILES` as the default resolved scope' "$skill"
  grep -qF "Do not independently guess or re-resolve the base." "$skill"
  grep -qF 'pass `BASE_REF`, `MERGE_BASE`, and filtered `REFACTOR_SCOPE_PATHS`' "$skill"
}

@test "AI slop candidates use the normal refactor safety loop" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "AI-slop findings enter the same one-slice loop, Fence, verification, commit, and recovery contract as every other candidate." "$skill"
  grep -qF "again after each verified slice" "$skill"
  grep -qF "Revalidate every remaining finding against current lines" "$skill"
  grep -qF "Each simplification is one pass through this loop." "$skill"
  grep -qF "pick exactly one target" "$skill"
  grep -qF "If a test fails, you changed behavior" "$skill"
}

@test "refactor safety epilogue keeps only residual completion checks" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local candidates
  local rewrite_verification

  candidates="$(sed -n '/^### 1. Pick one simplification$/,/^### 2. Emit a SIMPLICITY CHECK$/p' "$skill")"
  rewrite_verification="$(sed -n '/^For rewrite mode, confirm the end state/,/^If any applicable verification box/p' "$skill")"

  grep -qF "If the unchanged baseline fails, stop" "$skill"
  grep -qF 'reuse its successful `trackbed:verify:run` result after the post-checkpoint worktree equality check passes' "$skill"
  grep -qF "Prefer clarity over line count." "$skill"
  grep -qF "Defensive checks that caller, type, test, and history evidence prove redundant." <<<"$candidates"
  grep -qF "No bug found during the rewrite was silently folded in — any bug fix is a separate slice." <<<"$rewrite_verification"
  grep -qF "The default-mode loop owns baseline health, the Fence, scope, one-slice changes, unmodified tests, and recovery." "$skill"
}

@test "default mode reverts unclear slices and keeps working abstractions" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local candidates
  local apply_change
  local verify_commit
  local default_verification

  candidates="$(sed -n '/^### 1. Pick one simplification$/,/^### 2. Emit a SIMPLICITY CHECK$/p' "$skill")"
  apply_change="$(sed -n '/^### 3. Apply the change$/,/^### 4. Verify and commit$/p' "$skill")"
  verify_commit="$(sed -n '/^### 4. Verify and commit$/,/^### 5. Refresh and move to the next simplification$/p' "$skill")"
  default_verification="$(sed -n '/^The default-mode loop owns baseline health/,/^For rewrite mode, confirm the end state/p' "$skill")"

  grep -qF "Exclude a layer that does a job today: a seam that tests swap out, a boundary around a volatile dependency, or an interface with more than one real implementation." <<<"$candidates"
  grep -qF "Before verifying, judge the slice's diff: if it leaves the code no clearer, or introduces an idiom the surrounding code does not use, revert the slice" <<<"$apply_change"
  grep -qF "do not re-pick this one during the pass" <<<"$apply_change"
  grep -qF "when no slice was committed, say that no candidate earned a commit instead of declaring the pass complete" <<<"$apply_change"
  grep -qF "log one line naming the candidate and why" <<<"$apply_change"
  grep -qF "Only a slice that is clearer and uses only idioms the surrounding code already uses goes on to verification." <<<"$apply_change"
  grep -qF "When verification passes, record" <<<"$verify_commit"
  grep -qF "If the final diff fails this check, do not declare the pass complete" <<<"$default_verification"
  grep -qF "name the slice commits that did not add clarity, or say that none can be singled out, and stop and ask the user how to proceed." <<<"$default_verification"
}

@test "slice reverts remove created paths and confirm a clean slice" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local apply_change

  apply_change="$(sed -n '/^### 3. Apply the change$/,/^### 4. Verify and commit$/p' "$skill")"

  grep -qF 'To revert the slice, `git restore` the tracked paths in `SLICE_PATHS`, delete the paths the slice created, and require `git status --porcelain` limited to `SLICE_PATHS` to print nothing.' <<<"$apply_change"
  grep -qF "do not pick another candidate on a dirty slice" <<<"$apply_change"
}

@test "failed verification and rewrite scope retain their recovery actions" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "If a test fails, you changed behavior: revert the slice and either re-plan or reclassify it" "$skill"
  grep -qF "restore the recovery point or reclassify it as a behavior change" "$skill"
  grep -qF "Do not combine a rewrite with consistency renames." "$skill"
  grep -qF "handle the rename as a separate slice, often in a separate PR" "$skill"
}

@test "uncommitted input gets a separate verified recovery checkpoint" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local discovery_line
  local checkpoint_line

  grep -qF 'Run `trackbed:verify:run` on the unchanged starting tree.' "$skill"
  grep -qF 'instead of recording an unfiltered scope' "$skill"
  grep -qF "must never enter the checkpoint path set" "$skill"
  grep -qF 'Create one clearly labeled recovery checkpoint commit containing the exact pre-existing changes in `REFACTOR_SCOPE_PATHS` and no cleanup.' "$skill"
  grep -qF 'CHECKPOINT_INDEX_PATH=$(git rev-parse --git-path index)' "$skill"
  grep -qF "make a byte-for-byte backup of the actual index file" "$skill"
  grep -qF "Do not use a tree object as an index backup" "$skill"
  grep -qF "restore the actual index file byte-for-byte" "$skill"
  grep -qF "committed path set contains only" "$skill"
  grep -qF "Do not continue after a failed checkpoint commit." "$skill"
  grep -qF "do not refresh discovery against an uncreated baseline" "$skill"
  grep -qF "The checkpoint is a recovery boundary, not a simplification slice." "$skill"
  grep -qF "Never fold the first cleanup into it." "$skill"
  discovery_line="$(grep -n '^## Discover default-mode candidates$' "$skill" | cut -d: -f1)"
  checkpoint_line="$(grep -n '^## Establish a commit baseline$' "$skill" | cut -d: -f1)"
  test "$discovery_line" -lt "$checkpoint_line"
  grep -qF "stop without verifying, checkpointing, editing, or committing" "$skill"
}

@test "failed commit hooks restore out-of-scope worktree mutations" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "every tracked and untracked non-ignored worktree path" "$skill"
  grep -qF "Restore every hook-caused delta, including out-of-scope content changes, deletions, and newly created non-ignored paths" "$skill"
  grep -qF "restore every hook-caused delta, including out-of-scope changes and newly created non-ignored paths" "$skill"
  grep -qF "require the complete worktree inventory and snapshot to match" "$skill"
  grep -qF "the complete tracked and untracked non-ignored worktree still matches the verified snapshot" "$skill"
}

@test "AI slop discovery keeps generated-like files out of its candidates" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF 'generated files, vendored code, lockfiles, snapshots, or `*.d.ts` files' "$skill"
  grep -qF "These exclusions apply to the AI-slop aspect" "$skill"
}

@test "AI slop discovery fails closed and excludes visual redesign" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "Do not treat a failed reviewer call as an empty finding set or report the scope clean." "$skill"
  grep -qF "Visual redesign findings are not behavior-preserving simplifications." "$skill"
  grep -qF 'suggest `trackbed:pr:product-review` instead' "$skill"
  ! grep -qF "Generic AI-aesthetic UI defaults" "$skill" || false
  ! grep -qF "generic UI defaults" "$skill" || false
}

@test "simplification commits preserve complete scoped git state" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF 'Record the exact newline-delimited paths changed by this simplification as `SLICE_PATHS`.' "$skill"
  grep -qF 'Limit both staging and commit selection to `SLICE_PATHS`' "$skill"
  grep -qF "never use a blanket staging or commit operation" "$skill"
  grep -qF 'require its committed path set to equal `SLICE_PATHS`' "$skill"
  grep -qF "require the index to byte-match its backup" "$skill"
  grep -qF "require the complete worktree inventory and snapshot to match" "$skill"
}

@test "README documents the cleanup command migration" {
  grep -qF '/kramme:code:cleanup-ai' ../README.md
  grep -qF 'does not preserve the old arguments or side effects' ../README.md
  grep -qF '**Breaking:** Replace `/kramme:code:cleanup-ai` with `/kramme:code:refactor-pass`.' CHANGELOG.md
  python3 - <<'PYTEST'
from pathlib import Path

changelog = Path("CHANGELOG.md").read_text()
unreleased = changelog.split("## Unreleased\n", 1)[1].split("\n## [", 1)[0]
release = changelog.split("## [0.70.0]", 1)[1].split("\n## [", 1)[0]
assert "/kramme:code:cleanup-ai" not in unreleased
assert "**Breaking:** Replace `/kramme:code:cleanup-ai`" in release
assert "(#744)" in release
assert "Ship this command removal only in the next major release." not in changelog
PYTEST
}

@test "refactor pass reads the commit guard's protected list without keeping a copy" {
  local skill="skills/code:refactor-pass/SKILL.md"

  [ ! -e "skills/code:refactor-pass/references/protected-workflow-artifacts.txt" ]
  grep -qF '"${CLAUDE_PLUGIN_ROOT}/scripts/review-artifact-patterns.sh" --without-protected-artifacts' "$skill"

  printf '%s\0' REVIEW_OVERVIEW.md docs/reviews/PR_PLAN_W03A.md 'docs/keep me.md' >"$BATS_TEST_TMPDIR/paths"
  scripts/review-artifact-patterns.sh --without-protected-artifacts <"$BATS_TEST_TMPDIR/paths" >"$BATS_TEST_TMPDIR/actual"
  printf '%s\0' 'docs/keep me.md' >"$BATS_TEST_TMPDIR/expected"
  cmp "$BATS_TEST_TMPDIR/expected" "$BATS_TEST_TMPDIR/actual"
}

@test "protected workflow artifacts include the workflow output names the commit guard must block" {
  local output_name
  for output_name in \
    'REVIEW_OVERVIEW.md' \
    'CODEBASE_WEAKNESS_REPORT.md' \
    'OUTSIDE_VIEW_REPORT.md' \
    'REFACTOR_OPPORTUNITIES_OVERVIEW.md' \
    'AGENT_NATIVE_AUDIT.md' \
    'PR_PLAN_*.md' \
    'DEPRECATION_PLAN.md' \
    'DEPRECATION_PLAN_*.md'; do
    if ! grep -qxF "$output_name" "$PROTECTED_REGISTRY"; then
      printf 'missing protected artifact entry: %s\n' "$output_name" >&2
      return 1
    fi
  done
}
