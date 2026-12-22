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
    python3 - "$skill" <<'PY'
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
  assert_required_text "$HANDOFF" 'Use the fewest Pull Requests that a reviewer can each judge alone.'
  assert_required_text "$HANDOFF" 'Proposed Pull Requests: {N}'
  assert_required_text "$HANDOFF" 'Recommend a new session in the same workspace'
  assert_required_text "$HANDOFF" '/trackbed:code:breakdown-findings {absolute report path}'
  assert_required_text "$HANDOFF" '/trackbed:linear:breakdown-findings {absolute report path}'
  assert_required_text "$HANDOFF" 'write it only after the user agrees'
  assert_required_text "$HANDOFF" 'Printing a command is not permission to run it.'
}

@test "fixes done in the audit session start new agents instead of forks" {
  assert_required_text "$HANDOFF" "The user's choice wins."
  assert_required_text "$HANDOFF" 'give each file one owner'
  assert_required_text "$HANDOFF" 'Never fork this conversation for it'
  assert_required_text "$HANDOFF" 'use `fork_turns="none"`'
}

@test "the security audit keeps credential exposure out of the grouping" {
  assert_required_text "$SECURITY_SKILL" 'Keep suspected credential exposure out of the grouping and leave it with its security owner.'
}

@test "agent readiness samples files instead of reading the whole codebase" {
  assert_required_text "$READINESS_AGENT" '**Measure first, then sample.**'
  assert_required_text "$READINESS_AGENT" "Stop reading for a dimension once another file would not change its score or add a finding."
  assert_required_text "$READINESS_AGENT" '{Coverage: what was measured across the codebase, and which areas were sampled by reading}'
  assert_absent_text "$READINESS_AGENT" 'Explore thoroughly'
}
