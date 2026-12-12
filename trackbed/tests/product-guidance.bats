#!/usr/bin/env bats

load test_helper/common

@test "strategy asks before replacing existing work unless the user requested a direct update" {
  local skill="$BATS_TEST_DIRNAME/../skills/product:strategy/SKILL.md"
  assert_required_text "$skill" 'Before overwriting an existing `STRATEGY.md`, summarize the intended changes and ask for confirmation unless the user explicitly requested a direct update'
  assert_required_text "$skill" 'For a shared file without frontmatter, ask before adding it'
}

@test "demand validation requires publication consent even for a user-supplied path" {
  local skill="$BATS_TEST_DIRNAME/../skills/product:validate-demand/SKILL.md"
  assert_required_text "$skill" 'ask for confirmation unless the user explicitly requested overwriting that exact path'
  assert_required_text "$skill" 'Before writing to a tracked or non-ignored destination, warn that the report may be committed or published and require confirmation even when the user supplied that exact path'
  assert_required_text "$skill" 'stop and obtain fresh confirmation'
}

@test "design critique makes a tradeoff explicit and leaves the artifact untouched" {
  local skill="$BATS_TEST_DIRNAME/../skills/product:design-critic/SKILL.md"
  assert_required_text "$skill" 'Name the tradeoff and choose a side'
  assert_required_text "$skill" 'Governance and trust implications'
  assert_required_text "$skill" 'writes no files and makes no changes to the artifact under review'
}
