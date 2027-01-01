#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/../skills/workflow:sustain-work"
}

@test "only the user starts a run, and time is all the duration authorizes" {
  assert_required_text SKILL.md 'disable-model-invocation: true'
  assert_concepts SKILL.md "Rules" "authorizes time" "spending" "confidentiality" "widens the scope"
}

@test "a finished draft leads to more work, not to filler" {
  assert_concepts SKILL.md "Find more work" "backlog is empty" "draft" "discover"
  assert_concepts SKILL.md "Rules" "never sleep" "pad" "did not do"
}

@test "early finishes need a cause and the report separates kinds of time" {
  assert_concepts SKILL.md "5\\. Finish" "exhausted" "no open items" "every stage" "three discovery passes"
  assert_concepts SKILL.md "5\\. Finish" "never invent" "causes"
  assert_concepts SKILL.md "5\\. Finish" "elapsed" "worked" "automated" "blocked" "interrupted"
  assert_concepts SKILL.md "5\\. Finish" "early stop" "cause" "evidence"
}

@test "the limits are stated and supervisors stay with the user" {
  assert_concepts references/limits.md "When the hook does not hold the run" "trust" "Codex skips"
  assert_concepts references/limits.md "When the hook does not hold the run" "interrupts" "usage limit"
  assert_concepts references/limits.md "When the hook does not hold the run" "three refused stops" "instead of looping"
  assert_concepts references/limits.md "What to tell the user at the start" "unconfirmed|if the host runs it" "never start one yourself"
}
