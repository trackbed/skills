#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  OPERATIONS="shared/linear/references/mcp-operations.md"
}

@test "every skill that names a Linear tool points to the shared operations reference" {
  python3 - "$OPERATIONS" << 'PY'
import pathlib
import re
import sys

operations = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
rows = [line.split("|") for line in operations.splitlines() if line.startswith("| ")]
older = {name for row in rows if len(row) == 5 for name in re.findall(r"`([a-z]+(?:_[a-z]+)+)`", row[2])}
assert {"get_issue", "save_issue", "list_issues", "list_comments", "list_issue_statuses"} <= older, older

named = re.compile(r"(?<![A-Za-z0-9])(?:mcp__linear__)?(?:" + "|".join(sorted(older)) + r")(?![A-Za-z0-9_])")
link = "${CLAUDE_PLUGIN_ROOT}/" + sys.argv[1]
users = set()
missing = []
for skill in sorted(pathlib.Path("skills").iterdir()):
    entry = skill / "SKILL.md"
    if not entry.is_file():
        continue
    if any(named.search(path.read_text(encoding="utf-8")) for path in skill.rglob("*.md")):
        users.add(skill.name)
        if link not in entry.read_text(encoding="utf-8"):
            missing.append(skill.name)
assert "linear:issue-define" in users, users
assert not missing, f"SKILL.md does not name {link}: {missing}"
PY
}

@test "the operations reference matches by purpose and stops only when no tool fits" {
  assert_concepts "$OPERATIONS" "Rule" "match each operation" "by purpose, not by name"
  assert_concepts "$OPERATIONS" "Rule" "live schema" "before the first call"
  assert_concepts "$OPERATIONS" "Rule" "unavailable only when" "no connected tool"
  assert_concepts "$OPERATIONS" "Rule" "adds no permission"
}

@test "the operations reference maps the fields that issue workflows stop without" {
  local section="Differences in the Newer Catalog"
  assert_concepts "$OPERATIONS" "$section" "gitBranchName" "branchName"
  assert_concepts "$OPERATIONS" "$section" "issueStates" "stateType"
  assert_concepts "$OPERATIONS" "$section" "relationships" "issueRelations"
}

@test "relation guidance names both shapes and forbids the entry that removes relations" {
  local mapping="skills/siw:transfer-to-linear/references/linear-mapping.md"
  assert_concepts "$OPERATIONS" "Differences in the Newer Catalog" "never send \`unrelatedTo\`" "removes"
  assert_concepts "$mapping" "Dependencies" "blockedBy" "isBlockedBy"
  assert_concepts "$mapping" "Dependencies" "blocks" "isBlocking"
  assert_concepts "$mapping" "Dependencies" "relatedTo" "isRelatedTo"
  assert_concepts "$mapping" "Dependencies" "never send an \`unrelatedTo\`" "removes"
}
