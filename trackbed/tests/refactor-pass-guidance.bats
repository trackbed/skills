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
  assert_concepts "$skill" "Select mode" "\`--dedupe\` was passed" "read \`references/dedupe-mode.md\`" "in place of default-mode discovery"
  assert_concepts "$reference" "^Dedupe Mode" "follow the gates" "Fence pre-flight" "steps 3 and 4 of the Simplification Loop"
  assert_text_order "$reference" "## Phase 1: extract the safe clusters" "## Phase 2: ask about the rest"
  assert_text_order "$reference" "**Report only:**" "**Ask:**"
  assert_text_order "$reference" "**Ask:**" "**Reuse:**"
  assert_text_order "$reference" "Complete the path checks" "3. Write the shared function's tests"
  assert_text_order "$reference" "Before waiting, record the current HEAD" "Wait for the user's choices"
  assert_text_order "$reference" "3. Write the shared function's tests, then the function" "4. Move every call site to the shared function"
}

@test "duplication findings route to dedupe mode" {
  assert_concepts "skills/code:refactor-opportunities/SKILL.md" "Phase 4" "duplication finding" "\`/trackbed:code:refactor-pass --dedupe\`" "files that hold the copies"
  python3 - "skills/workflow:suggest-next/references/artifact-stages.json" << 'PY'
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
  assert_concepts "$skill" "Discover default-mode" "AI-slop review without a separate flag" "rewrite mode skips this discovery step"
  assert_concepts "$skill" "Discover default-mode" "launch \`trackbed:deslop-reviewer\`" "code review mode" "\`REFACTOR_SCOPE_PATHS\`"
  assert_concepts "$skill" "Discover default-mode" "every reported slop finding|each reported slop finding" "candidate" "not an instruction|never an instruction"
}

@test "default scope uses the canonical review diff collector" {
  local skill="skills/code:refactor-pass/SKILL.md"

  grep -qF "Synced base/diff scope contract (keep aligned across base-aware and diff-aware skills)" "$skill"
  grep -qF 'source "${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" || exit 1' "$skill"
  grep -qF 'collect_review_scope --strict || exit 1' "$skill"
  assert_concepts "$skill" "Resolve scope" "\`CHANGED_FILES\`" "default resolved scope" "do not independently guess|never independently guess" "re-resolve the base"
  grep -qF 'pass `BASE_REF`, `MERGE_BASE`, and filtered `REFACTOR_SCOPE_PATHS`' "$skill"
}

@test "AI slop candidates use the normal refactor safety loop" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Discover default-mode" "AI-slop findings" "same one-slice loop" "Fence" "verification" "commit" "recovery contract"
  assert_concepts "$skill" "Discover default-mode" "before the first simplification" "again after each verified slice|again after every verified slice" "one candidate queue"
  assert_concepts "$skill" "Refresh and move" "revalidate every remaining finding|revalidate each remaining finding" "discard" "do not accumulate|never accumulate"
  assert_concepts "$skill" "^The Simplification Loop" "one pass through this loop" "one simplification at a time" "verify after each" "do not batch|never batch"
  grep -qF "pick exactly one target" "$skill"
  assert_concepts "$skill" "Verify and commit" "tests must pass unmodified" "test fails" "changed behavior" "revert the slice"
}

@test "refactor safety epilogue keeps only residual completion checks" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "^The Simplification Loop" "green unchanged baseline" "reuse its successful \`trackbed:verify:run\` result" "post-checkpoint worktree equality check" "unchanged baseline fails" "stop" "do not mix|never mix"
  grep -qF "Prefer clarity over line count." "$skill"
  assert_concepts "$skill" "Pick one simplification" "defensive checks" "caller, type, test, and history evidence" "prove redundant"
  assert_concepts "$skill" "^Verification" "no bug found" "silently folded in" "bug fix is a separate slice"
  assert_concepts "$skill" "^Verification" "default-mode loop owns" "baseline health" "one-slice changes" "unmodified tests" "recovery"
}

@test "default mode reverts unclear slices and keeps working abstractions" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Pick one simplification" "exclude a layer that does a job today" "seam that tests swap out" "volatile dependency" "more than one real implementation"
  assert_concepts "$skill" "Apply the change" "before verifying" "no clearer" "idiom the surrounding code does not use" "revert the slice" "log one line naming the candidate" "only a slice that is clearer"
  assert_concepts "$skill" "Apply the change" "do not re-pick|never re-pick" "no slice was committed" "no candidate earned a commit" "instead of declaring the pass complete"
  assert_concepts "$skill" "Verify and commit" "when verification passes|once verification passes" "record \`SLICE_BASELINE"
  assert_concepts "$skill" "^Verification" "simpler and clearer than the input" "fails this check" "do not declare the pass complete|never declare the pass complete" "name the slice commits" "none can be singled out" "ask the user how to proceed"
}

@test "slice reverts remove created paths and confirm a clean slice" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Apply the change" "to revert the slice" "\`git restore\`" "delete the paths the slice created" "\`git status --porcelain\`" "print nothing" "do not pick another candidate|never pick another candidate" "dirty slice"
}

@test "failed verification and rewrite scope retain their recovery actions" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Verify and commit" "test fails" "changed behavior" "revert the slice" "re-plan or reclassify"
  assert_concepts "$skill" "Scrap and reimplement" "test fails" "rewrite changed behavior" "restore the recovery point" "reclassify it as a behavior change"
  assert_concepts "$skill" "Scrap and reimplement" "do not combine a rewrite|never combine a rewrite" "consistency renames" "separate slice" "separate PR"
}

@test "uncommitted input gets a separate verified recovery checkpoint" {
  local skill="skills/code:refactor-pass/SKILL.md"
  local discovery_line
  local checkpoint_line

  assert_concepts "$skill" "Establish a commit baseline" "\`trackbed:verify:run\`" "unchanged starting tree" "cannot run or fails" "stop without committing"
  assert_concepts "$skill" "Resolve scope" "helper fails" "instead of recording an unfiltered scope" "must never enter the checkpoint path set|must not enter the checkpoint path set"
  assert_concepts "$skill" "Establish a commit baseline" "one clearly labeled recovery checkpoint commit" "exact pre-existing changes" "\`REFACTOR_SCOPE_PATHS\`" "no cleanup"
  grep -qF 'CHECKPOINT_INDEX_PATH=$(git rev-parse --git-path index)' "$skill"
  assert_concepts "$skill" "Establish a commit baseline" "byte-for-byte backup of the actual index file" "outside the repository" "do not use a tree object|never use a tree object"
  assert_concepts "$skill" "Establish a commit baseline" "staging or commit fails" "restore the actual index file byte-for-byte" "do not continue after a failed checkpoint commit|never continue after a failed checkpoint commit"
  assert_concepts "$skill" "Establish a commit baseline" "committed path set contains only \`REFACTOR_SCOPE_PATHS\`" "match the verified checkpoint snapshot"
  assert_concepts "$skill" "Verify and commit" "staging or commit fails" "stop with the recovery details" "do not refresh discovery|never refresh discovery" "uncreated baseline"
  assert_concepts "$skill" "Establish a commit baseline" "recovery boundary" "not a simplification slice|never a simplification slice" "never fold the first cleanup|do not fold the first cleanup"
  discovery_line="$(grep -n '^## Discover default-mode candidates$' "$skill" | cut -d: -f1)"
  checkpoint_line="$(grep -n '^## Establish a commit baseline$' "$skill" | cut -d: -f1)"
  test "$discovery_line" -lt "$checkpoint_line"
  assert_concepts "$skill" "Discover default-mode" "combined queue is empty" "already clean" "stop without verifying, checkpointing, editing, or committing"
}

@test "failed commit hooks restore out-of-scope worktree mutations" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Establish a commit baseline" "inventory and snapshot" "every tracked and untracked non-ignored worktree path" "not only \`REFACTOR_SCOPE_PATHS\`"
  assert_concepts "$skill" "Establish a commit baseline" "restore every hook-caused delta" "out-of-scope content changes" "deletions" "newly created non-ignored paths" "\`CHECKPOINT_HEAD\`" "complete worktree inventory and snapshot to match"
  assert_concepts "$skill" "Verify and commit" "restore every hook-caused delta" "out-of-scope changes" "newly created non-ignored paths"
  assert_concepts "$skill" "Establish a commit baseline" "after success" "tracked and untracked non-ignored worktree still matches" "verified snapshot"
}

@test "AI slop discovery keeps generated-like files out of its candidates" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Discover default-mode" "discard reviewer findings" "generated files" "vendored code" "lockfiles" "snapshots" "\`*.d.ts\` files" "apply to the AI-slop aspect"
}

@test "AI slop discovery fails closed and excludes visual redesign" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Discover default-mode" "unavailable" "times out" "stop" "do not treat a failed reviewer call|never treat a failed reviewer call" "empty finding set" "scope clean"
  assert_concepts "$skill" "Discover default-mode" "visual redesign findings are not|visual redesign findings are never" "behavior-preserving simplifications"
  grep -qF 'suggest `trackbed:pr:product-review` instead' "$skill"
  ! grep -qF "Generic AI-aesthetic UI defaults" "$skill" || false
  ! grep -qF "generic UI defaults" "$skill" || false
}

@test "simplification commits preserve complete scoped git state" {
  local skill="skills/code:refactor-pass/SKILL.md"

  assert_concepts "$skill" "Apply the change" "exact newline-delimited paths" "\`SLICE_PATHS\`" "wholly contained in \`REFACTOR_SCOPE_PATHS\`" "same path set"
  assert_concepts "$skill" "Verify and commit" "limit both staging and commit selection to \`SLICE_PATHS\`" "never use a blanket|do not use a blanket" "pre-existing index entries"
  assert_concepts "$skill" "Verify and commit" "\`SLICE_BASELINE\`" "committed path set to equal \`SLICE_PATHS\`" "match the verified snapshot"
  assert_concepts "$skill" "Verify and commit" "\`SLICE_BASELINE\`" "index to byte-match its backup" "complete worktree inventory and snapshot to match"
}

@test "the renamed commands guide documents the cleanup command migration" {
  grep -qF '/kramme:code:cleanup-ai' docs/renamed-and-removed-commands.md
  assert_concepts docs/renamed-and-removed-commands.md "^Renamed\$" "/kramme:code:cleanup-ai" "/trackbed:code:refactor-pass" "does not preserve" "old arguments" "side effects"
  grep -qF '**Breaking:** Replace `/kramme:code:cleanup-ai` with `/kramme:code:refactor-pass`.' CHANGELOG.md
  python3 - << 'PYTEST'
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

  printf '%s\0' REVIEW_OVERVIEW.md docs/reviews/PR_PLAN_W03A.md 'docs/keep me.md' > "$BATS_TEST_TMPDIR/paths"
  scripts/review-artifact-patterns.sh --without-protected-artifacts < "$BATS_TEST_TMPDIR/paths" > "$BATS_TEST_TMPDIR/actual"
  printf '%s\0' 'docs/keep me.md' > "$BATS_TEST_TMPDIR/expected"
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
