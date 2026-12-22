#!/usr/bin/env bats
#
# An audit ends by grouping its findings into Pull Requests and moving the fixes
# to a new session, so the fixes do not pay for everything the audit read.

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  HANDOFF="shared/findings/references/audit-handoff.md"
  REFACTOR_SKILL="skills/code:refactor-opportunities/SKILL.md"
  READINESS_SKILL="skills/code:agent-readiness/SKILL.md"
  READINESS_AGENT="skills/code:agent-readiness/references/dimension-agent.md"
  CONFIG_SKILL="skills/code:audit-agent-config/SKILL.md"
  SECURITY_SKILL="skills/code:audit-security/SKILL.md"
}

@test "each codebase audit reads the shared hand-off and skips it for callers" {
  local skill
  for skill in "$REFACTOR_SKILL" "$READINESS_SKILL" "$CONFIG_SKILL" "$SECURITY_SKILL"; do
    # The guard and the path share a line, so one cannot be dropped without the other.
    python3 - "$skill" << 'PY'
import pathlib
import sys

path = "${CLAUDE_PLUGIN_ROOT}/shared/findings/references/audit-handoff.md"
lines = [line for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if path in line]
if len(lines) != 1 or "Unless another skill invoked this one" not in lines[0]:
    raise SystemExit(f"{sys.argv[1]}: expected one guarded audit hand-off, found {lines}")
PY
  done
}

@test "the hand-off groups findings and recommends a new session without starting it" {
  assert_concepts "$HANDOFF" "Group the Findings" "fewest Pull Requests" "reviewer" "judge alone"
  assert_required_text "$HANDOFF" 'Proposed Pull Requests: {N}'
  assert_concepts "$HANDOFF" "Move the Work" "recommend" "new session" "same workspace"
  assert_required_text "$HANDOFF" '/trackbed:code:breakdown-findings {absolute report path}'
  assert_required_text "$HANDOFF" '/trackbed:linear:breakdown-findings {absolute report path}'
  assert_concepts "$HANDOFF" "Move the Work" "shell-quote" "report path" "one argument"
  assert_concepts "$HANDOFF" "Move the Work" "save the report" "only after the user agrees"
  assert_concepts "$HANDOFF" "Move the Work" "printing a command" "not permission"
}

@test "fixes done in the audit session start new agents instead of forks" {
  assert_concepts "$HANDOFF" "If the User Asks" "user's choice" "wins"
  assert_concepts "$HANDOFF" "If the User Asks" "each file" "one owner"
  assert_concepts "$HANDOFF" "If the User Asks" "start each agent new" "never fork this conversation"
  assert_required_text "$HANDOFF" 'use `fork_turns="none"`'
}

@test "the security audit keeps credential exposure out of the grouping" {
  assert_concepts "$SECURITY_SKILL" "" "credential exposure" "out of the grouping" "security owner"
}

@test "agent readiness samples files instead of reading the whole codebase" {
  assert_concepts "$READINESS_AGENT" "" "measure first" "sample" "stop reading" "another file would not change its score"
  assert_concepts "$READINESS_AGENT" "" "coverage" "measured across the codebase" "areas were sampled"
  assert_absent_text "$READINESS_AGENT" 'Explore thoroughly'
}
