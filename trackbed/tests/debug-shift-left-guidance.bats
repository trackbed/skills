#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  skill="skills/debug:shift-left/SKILL.md"
  proof="shared/debug/references/shift-left.md"
  resource='${CLAUDE_PLUGIN_ROOT}/shared/debug/references/shift-left.md'
}

@test "shift left takes one known correction and leaves the fix local" {
  assert_required_text "$skill" "disable-model-invocation: true"
  assert_required_text "$skill" "user-invocable: true"
  assert_concepts "$skill" "Scope" "latest" "correction" "conversation"
  assert_concepts "$skill" "Scope" "do not" "commit" "push"
  assert_concepts "$skill" "Scope" "ask before" "dependencies" "CI" "public interfaces"
  assert_concepts "$skill" "Scope" "unknown" "trackbed:debug:investigate"
  assert_concepts "$skill" "Scope" "repository-wide" "trackbed:code:encode-constraint"
}

@test "selection accounts for the missed check and the earliest reliable signal" {
  assert_required_text "$skill" "$resource"
  assert_concepts "$proof" "Choose" "earliest" "reliably" "valid"
  assert_concepts "$proof" "Choose" "existing check" "skip|skips|exclude" "duplicate"
  assert_concepts "$proof" "Choose" "type" "lint" "behavior"
  assert_concepts "$skill" "Fix and prove" "local verification" "existing CI" "preserve" "fix"
  assert_concepts "$skill" "Fix and prove" "infeasible" "verify" "human judgment"
  assert_concepts "$skill" "Report" "before" "after" "command" "diagnostic"
}

@test "proof isolates the fix and rejects false red and false green" {
  assert_concepts "$proof" "Prove" "before" "fix" "diagnostic" "unrelated"
  assert_concepts "$proof" "Prove" "already fixed" "isolated" "never" "working tree"
  assert_concepts "$proof" "Prove" "same" "command" "pass|passes" "valid"
  assert_concepts "$proof" "Prove" "unverified" "skip|skips" "prose"
  assert_concepts "$proof" "Prove" "never" "weaken" "check"
}

@test "investigation and accepted review fixes use the same proof within their gates" {
  local investigate="skills/debug:investigate/SKILL.md"
  local resolve="skills/pr:resolve-review/SKILL.md"
  assert_required_text "$investigate" "$resource"
  assert_concepts "$investigate" "7a" "regression test" "before" "fix only"
  assert_concepts "$investigate" "7a" "test was selected" "neither" "reproduce" "skip the fix"
  assert_concepts "$investigate" "7a" "fix only" "skipped test" "7b"
  assert_required_text "$resolve" "$resource"
  assert_concepts "$resolve" "Step 3: Implement fixes" "accepted" "defect" "scope" "Step 4"
  assert_concepts "skills/pr:resolve-review/references/team-mode.md" "Spawn" "shift-left.md" "ownership"
}

@test "completion claims reuse a recorded failure and never stash a fix under shift left" {
  local claims="skills/verify:run/references/completion-claims.md"
  assert_concepts "$claims" "Red-green check" "same test" "before the fix" "leave the fix in place"
  assert_concepts "$claims" "Red-green check" "shift-left.md" "isolated" "never stash"
}

@test "the repository-wide constraint workflow routes known behavior fixes" {
  assert_concepts "skills/code:encode-constraint/SKILL.md" "Goal" "behavior" "trackbed:debug:shift-left"
}
