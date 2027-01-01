#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/../skills/product:investigation-prompts"
}

@test "route prompt collections separately from research and launching audits" {
  assert_required_text SKILL.md 'disable-model-invocation: true'
  assert_required_text SKILL.md 'user-invocable: true'
  assert_concepts SKILL.md "Choose the operation" "cited answer" 'trackbed:research' 'trackbed:workflow:plan-investigations'
  assert_concepts SKILL.md "" "never launch" "investigations" "workspaces"
  assert_concepts SKILL.md "Choose the operation" "review overlap" "write nothing"
}

@test "compare responsibility and preserve independent checks before reconciliation" {
  local guide=references/coordination.md
  assert_concepts "$guide" "Review the set" "decision" "repeated" "scenario" "deliverable"
  assert_concepts "$guide" "Review the set" "merge" "retire" "independent checks"
  assert_concepts "$guide" "Reconcile a batch" "freeze" "before comparing"
  assert_concepts "$guide" "Reconcile a batch" "shared observation" "once"
  assert_concepts "$guide" "Reconcile a batch" "contradictions" "retest"
}

@test "name the resolved helper path where Claude Code substitutes the plugin root" {
  assert_required_text SKILL.md '${CLAUDE_PLUGIN_ROOT}/skills/product:investigation-prompts/scripts/collection.py'
}

@test "reserve time for a permission-aware interactive ending" {
  assert_concepts SKILL.md "Build and hand off" "12 active hours" "presentation" "never pad"
  assert_concepts SKILL.md "Build and hand off" "agent" "trackbed:workflow:sustain-work" "budget"
  assert_concepts assets/prompt.md "Active work plan" "finished draft" "improve" "stop early only"
  assert_concepts assets/prompt.md "Final interactive presentation" "Conductor Artifact" "local artifacts skill" "explicit permission" "offline HTML"
  assert_concepts assets/prompt.md "Final interactive presentation" "keyboard" "reset" "unverified"
}
