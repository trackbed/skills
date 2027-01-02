#!/usr/bin/env bats

load test_helper/common

setup() {
  collect="$BATS_TEST_DIRNAME/../skills/workflow:plan-investigations/references/collect.md"
}

@test "collection checks older scan coverage even when there are no findings to compare" {
  local section="Settle on One Commit"
  assert_concepts "$collect" "$section" "older report" "zero findings|no findings" "scope" "git" "diff"
  assert_concepts "$collect" "$section" "changed" "unverifiable|cannot verify" "partial" "Not Merged"
  assert_concepts "$collect" "$section" "older finding" "callers" "unchanged|no change"
}

@test "collection saves conflict decisions and rechecks the report before handing it off" {
  local section="7. Report"
  assert_concepts "$collect" "$section" "decision" "Scope notes" "rejected|declined" "Not Merged" "source"
  assert_concepts "$collect" "$section" "step 6" "before" "commands"
  assert_concepts "$collect" "$section" "no active findings" "stop"
}
