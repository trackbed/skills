#!/usr/bin/env bats

load test_helper/common

setup() {
  skill="$BATS_TEST_DIRNAME/../skills/setup/SKILL.md"
}

@test "setup qualifies only a known task and preserves the global verdict" {
  assert_concepts "$skill" Workflow "--json" "--help" "directly" "output"
  assert_concepts "$skill" Workflow "task" "conversation" "without asking" "verdict" "unchanged"
  assert_concepts "$skill" Workflow "Blocked" "first required" "rerun" "/trackbed:setup" "priority"
}

@test "setup points to the original conversation for inline reviews and the report for saved reviews" {
  assert_concepts "$skill" Workflow "--inline" "original conversation" "neither creates nor updates" "REVIEW_OVERVIEW.md"
  assert_concepts "$skill" Workflow "REVIEW_OVERVIEW.md" "root" ".context/" "no new review"
}

@test "setup distinguishes reviewing a branch and capturing browser evidence" {
  assert_concepts "$skill" Workflow "branch" "--no-diff-comments" "gh" "failed base lookup" "--base"
  assert_concepts "$skill" Workflow "cloud" "code-only" "browser" "local" "/trackbed:pr:product-review"
}

@test "setup leaves service access and command activation to manual checks" {
  assert_concepts "$skill" Workflow "never" "run the task" "probe a service"
  assert_concepts "$skill" Workflow "manual check" "connector" "cannot" "access" "cached" "activation"
}
