#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  skill="skills/linear:dependency-map/SKILL.md"
}

@test "dependency map resolves one team and follows every page without modifying Linear" {
  assert_required_text "$skill" 'name: linear:dependency-map'
  assert_required_text "$skill" 'disable-model-invocation: true'
  assert_required_text "$skill" '${CLAUDE_PLUGIN_ROOT}/shared/linear/references/mcp-operations.md'
  assert_concepts "$skill" 'Linear dependency map' 'never' 'change Linear' 'launch work' 'publish'
  assert_concepts "$skill" 'Collect the team' 'only team' 'ask' 'ambiguous'
  assert_concepts "$skill" 'Collect the team' 'every open team issue' 'cursor' 'offset' 'deduplicate' 'archived'
  assert_concepts "$skill" 'Collect the team' 'read fails' 'partial' 'retain'
}

@test "dependency map verifies agent readiness independently of prerequisites and graph reach" {
  assert_required_text "$skill" '${CLAUDE_PLUGIN_ROOT}/shared/linear/references/agent-readiness.md'
  assert_concepts "$skill" 'Collect the team' 'blocks' 'blockedBy' 'related' 'context'
  assert_concepts "$skill" 'Check agent-readiness' 'comments' 'inputs' 'repository' 'evidence'
  assert_concepts "$skill" 'Check agent-readiness' 'missing' 'needs-refinement' 'human-only'
  assert_concepts "$skill" 'Check agent-readiness' 'startability' 'agent-ready' 'ready-to-start' 'unstarted'
  assert_concepts "$skill" 'Check agent-readiness' 'agent-ready-with-owner-review' 'ownerReview' 'assignee' 'manual handoff'
  assert_concepts "$skill" 'Check agent-readiness' 'already prepared' 'owner acceptance' '"checks": "waiting"'
  assert_concepts "skills/linear:dependency-map/references/snapshot.md" 'Snapshot format' 'already prepared' '"checks": "waiting"' 'backlog' 'unstarted'
  assert_concepts "$skill" 'Build and deliver' 'autonomous and manual dependents separately' 'Owner review line' 'even when waiting'
  assert_concepts "$skill" 'Build and deliver' 'cycles' 'direct' 'downstream' 'startable blocker'
}

@test "the documented snapshot builds an offline page with the bundled runtime" {
  local root="$PWD/skills/linear:dependency-map"
  assert_required_text "$skill" '${CLAUDE_PLUGIN_ROOT}/skills/linear:dependency-map/scripts/build-map.py'
  cd "$BATS_TEST_TMPDIR"
  sed -n '/^```json$/,/^```$/{ /^```/!p; }' "$root/references/snapshot.md" > example.json
  run python3 "$root/scripts/build-map.py" example.json
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
  python3 - "$root/assets/map.js" "$output" << 'PY'
import json, pathlib, sys
summary = json.loads(sys.argv[2])
assert summary["open"] == 3 and summary["blocking"] == 2
assert summary["first"] is None and summary["top"][0]["frees"] == []
assert summary["top"][1]["frees_manual"] == ["ENG-11"]
assert summary["manual"] == []
page = pathlib.Path(summary["path"]).read_text()
assert "Owner review (ENG-11): Data owner must accept the proposed record" in page
runtime = pathlib.Path(sys.argv[1]).read_text()
assert f"<script>{runtime}</script>" in page
assert "default-src 'none'" in page and "script-src 'sha256-" in page
PY
}
