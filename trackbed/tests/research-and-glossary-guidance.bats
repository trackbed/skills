#!/usr/bin/env bats

load test_helper/common

@test "research asks before writing outside the working tree or replacing an existing file" {
  local skill="$BATS_TEST_DIRNAME/../skills/research/SKILL.md"
  assert_required_text "$skill" 'Output path resolves outside the working tree | Warn with the exact resolved path and write only after explicit confirmation'
  assert_required_text "$skill" 'Output path already exists | Ask whether to overwrite, refresh, choose a suffixed path, or abort'
}

@test "the glossary preserves existing terms and requires confirmation before creation" {
  local skill="$BATS_TEST_DIRNAME/../skills/docs:ubiquitous-language/SKILL.md"
  assert_required_text "$skill" 'emit a `CONFUSION` marker and ask before merging'
  assert_required_text "$skill" 'treat it as the merge target'
  assert_required_text "$skill" 'If the merge would drop committed terms, emit `ASK FIRST`'
  assert_required_text "$skill" 'ask the user to confirm before writing the new file'
  assert_required_text "$skill" 'If the runtime cannot ask, stop before writing'
}
