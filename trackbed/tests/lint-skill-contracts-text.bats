#!/usr/bin/env bats
# Text, required-file, and heading contracts checked against fixture registries.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

write_text_contract_inventory_fixture() {
  write_file "$TMP_ROOT/contracts/a.md" << 'EOF'
Canonical inventory marker: alpha
EOF
  write_file "$TMP_ROOT/contracts/b.md" << 'EOF'
Canonical inventory marker: alpha
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    {
      "name": "sample-inventoried-contract",
      "extract_regex": "Canonical inventory marker: ([A-Za-z]+)",
      "inventory": {
        "glob": "contracts/*.md",
        "marker": "Canonical inventory marker:"
      },
      "paths": [
        "contracts/a.md",
        "contracts/b.md"
      ]
    }
  ]
}
EOF
}

@test "registry consumers reject every non-object JSON kind with path context" {
  local consumer
  local fixture

  for consumer in "$SCRIPT" "$COMPONENT_GENERATOR"; do
    for fixture in "null" "[]" '"scalar"' "false" "42"; do
      printf '%s\n' "$fixture" > "$TMP_ROOT/registry.yaml"

      run python3 "$consumer" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

      [ "$status" -eq 1 ]
      [[ "$output" == *"$TMP_ROOT/registry.yaml"* ]] || false
      [[ "$output" == *"registry must be a JSON object"* ]] || false
    done
  done
}

@test "registry consumers report a clean error for an unreadable registry path" {
  local consumer
  local registry_path

  mkdir "$TMP_ROOT/registry.yaml"
  registry_path="$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$TMP_ROOT/registry.yaml")"

  for consumer in "$SCRIPT" "$COMPONENT_GENERATOR"; do
    run python3 "$consumer" --repo-root "$TMP_ROOT" --registry "$registry_path"

    [ "$status" -eq 1 ]
    [[ "$output" == *"$registry_path"* ]] || false
    [[ "$output" == *"cannot read registry"* ]] || false
    [[ "$output" != *"Traceback"* ]] || false
  done
}

@test "malformed contract entries fail cleanly instead of crashing with a traceback" {
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    { "extract_regex": "x" }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" != *"Traceback"* ]] || false
  [[ "$output" == *"entry missing required string key 'name'"* ]] || false
}

@test "text contract drift fails with precise contract name" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "Contract: alpha"
  write_minimal_skill "$TMP_ROOT/trackbed/skills/b/SKILL.md" "Contract: beta"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    {
      "name": "sample-text-contract",
      "extract_regex": "Contract: ([A-Za-z]+)",
      "paths": [
        "trackbed/skills/a/SKILL.md",
        "trackbed/skills/b/SKILL.md"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-text-contract"* ]] || false
  [[ "$output" == *"differs"* ]] || false
}

@test "text contract inventory accepts a fully synchronized tree" {
  write_text_contract_inventory_fixture

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
}

@test "text contract inventory rejects an unregistered marked copy" {
  write_text_contract_inventory_fixture
  write_file "$TMP_ROOT/contracts/unregistered.md" << 'EOF'
Canonical inventory marker: alpha
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"discovered unregistered contract copy: contracts/unregistered.md"* ]] || false
  [[ "$output" == *"registered inventory count 2 does not equal discovered count 3"* ]] || false
}

@test "text contract inventory rejects a missing registered copy" {
  write_text_contract_inventory_fixture
  rm "$TMP_ROOT/contracts/b.md"

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"registered path is missing: contracts/b.md"* ]] || false
  [[ "$output" == *"registered contract copy is not discoverable: contracts/b.md"* ]] || false
  [[ "$output" == *"registered inventory count 2 does not equal discovered count 1"* ]] || false
}

@test "text contract inventory still rejects divergent marked values" {
  write_text_contract_inventory_fixture
  write_file "$TMP_ROOT/contracts/b.md" << 'EOF'
Canonical inventory marker: beta
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-inventoried-contract"* ]] || false
  [[ "$output" == *"differs"* ]] || false
}

@test "text contract inventory rejects duplicate markers in one copy" {
  write_text_contract_inventory_fixture
  write_file "$TMP_ROOT/contracts/b.md" << 'EOF'
Canonical inventory marker: alpha
Canonical inventory marker: alpha
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"contracts/b.md contains 2 inventory markers; expected exactly 1"* ]] || false
}

@test "siw main spec ambiguity contract drift fails with precise contract name" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
Synced SIW main-spec ambiguity contract (keep aligned across SIW spec detectors): when multiple spec candidates remain after deterministic heading/filename matching, auto mode stops with MISSING REQUIREMENT and interactive mode asks the user which file is the main spec.
EOF
  write_file "$TMP_ROOT/trackbed/skills/b/SKILL.md" << 'EOF'
Synced SIW main-spec ambiguity contract (keep aligned across SIW spec detectors): when multiple spec candidates remain after deterministic heading/filename matching, auto mode picks the first candidate and interactive mode asks the user which file is the main spec.
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    {
      "name": "siw-main-spec-ambiguity-rule",
      "extract_regex": "Synced SIW main-spec ambiguity contract \\(keep aligned across SIW spec detectors\\):\\s*(when multiple spec candidates remain after deterministic heading/filename matching, auto mode .*? and interactive mode asks the user which file is the main spec\\.)",
      "paths": [
        "trackbed/skills/a/SKILL.md",
        "trackbed/skills/b/SKILL.md"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"siw-main-spec-ambiguity-rule"* ]] || false
  [[ "$output" == *"differs"* ]] || false
}

@test "ordered heading drift fails" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## Current Progress\n\n### Last Completed\n\n### Project Status'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "ordered_heading_contracts": [
    {
      "name": "sample-heading-contract",
      "headings": [
        "## Current Progress",
        "### Project Status",
        "### Last Completed"
      ],
      "paths": [
        "trackbed/skills/a/SKILL.md"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-heading-contract"* ]] || false
  [[ "$output" == *"missing or out-of-order heading"* ]] || false
}

@test "required file contract accepts frontmatter and required text" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'PLAN ROUTE: direct\nMISSING REQUIREMENT'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "required_file_contracts": [
    {
      "name": "sample-required-file-contract",
      "path": "trackbed/skills/a/SKILL.md",
      "frontmatter": {
        "name": "test-skill",
        "user-invocable": true
      },
      "contains": [
        "PLAN ROUTE:",
        "MISSING REQUIREMENT"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "required file contract frontmatter drift fails with precise field" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "PLAN ROUTE: direct"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "required_file_contracts": [
    {
      "name": "sample-required-file-contract",
      "path": "trackbed/skills/a/SKILL.md",
      "frontmatter": {
        "name": "expected-skill"
      },
      "contains": [
        "PLAN ROUTE:"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-required-file-contract"* ]] || false
  [[ "$output" == *"frontmatter field 'name' expected 'expected-skill'"* ]] || false
}

@test "required file contract missing marker fails" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "PLAN ROUTE: direct"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "required_file_contracts": [
    {
      "name": "sample-required-file-contract",
      "path": "trackbed/skills/a/SKILL.md",
      "contains": [
        "MISSING REQUIREMENT"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-required-file-contract"* ]] || false
  [[ "$output" == *"is missing required text 'MISSING REQUIREMENT'"* ]] || false
}

@test "multiline text contract drift fails" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill-a
description: Test skill A
disable-model-invocation: false
user-invocable: true
---
```bash
COLLECT_ARGS=(--strict --format json)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

RESOLVED=$(${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh "${COLLECT_ARGS[@]}") || {
  echo "Base/diff collection failed; see the message above and stop." >&2
  exit 1
}

parse_review_diff_json() {
  local field="$1"
  REVIEW_DIFF_JSON="$RESOLVED" REVIEW_DIFF_FIELD="$field" python3 - <<'PY'
import json
PY
}

BASE_REF=$(parse_review_diff_json base_ref) || exit 1
BASE_BRANCH=$(parse_review_diff_json base_branch) || exit 1
MERGE_BASE=$(parse_review_diff_json merge_base) || exit 1
CHANGED_FILES=$(parse_review_diff_json changed_files) || exit 1
```
EOF
  write_file "$TMP_ROOT/trackbed/skills/b/SKILL.md" << 'EOF'
---
name: test-skill-b
description: Test skill B
disable-model-invocation: false
user-invocable: true
---
```bash
COLLECT_ARGS=(--strict --format json)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

RESOLVED=$(${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh "${COLLECT_ARGS[@]}") || {
  echo "Base/diff collection failed; see the message above and stop." >&2
  exit 2
}

parse_review_diff_json() {
  local field="$1"
  REVIEW_DIFF_JSON="$RESOLVED" REVIEW_DIFF_FIELD="$field" python3 - <<'PY'
import json
PY
}

BASE_REF=$(parse_review_diff_json base_ref) || exit 1
BASE_BRANCH=$(parse_review_diff_json base_branch) || exit 1
MERGE_BASE=$(parse_review_diff_json merge_base) || exit 1
CHANGED_FILES=$(parse_review_diff_json changed_files) || exit 1
```
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    {
      "name": "sample-multiline-text-contract",
      "extract_regex": "(?s)(COLLECT_ARGS=\\(--strict --format json\\).*?CHANGED_FILES=\\$\\(parse_review_diff_json changed_files\\) \\|\\| exit 1)",
      "paths": [
        "trackbed/skills/a/SKILL.md",
        "trackbed/skills/b/SKILL.md"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-multiline-text-contract"* ]] || false
  [[ "$output" == *"differs"* ]] || false
}

@test "linewise multiline text contract catches line-boundary drift" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill-a
description: Test skill A
disable-model-invocation: false
user-invocable: true
---
```bash
COLLECT_ARGS=(--strict --format json)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

RESOLVED=$(${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh "${COLLECT_ARGS[@]}") || {
  echo "Base/diff collection failed; see the message above and stop." >&2
  exit 1
}

parse_review_diff_json() {
  local field="$1"
  REVIEW_DIFF_JSON="$RESOLVED" REVIEW_DIFF_FIELD="$field" python3 - <<'PY'
import json
PY
}

BASE_REF=$(parse_review_diff_json base_ref) || exit 1
BASE_BRANCH=$(parse_review_diff_json base_branch) || exit 1
MERGE_BASE=$(parse_review_diff_json merge_base) || exit 1
CHANGED_FILES=$(parse_review_diff_json changed_files) || exit 1
```
EOF
  write_file "$TMP_ROOT/trackbed/skills/b/SKILL.md" << 'EOF'
---
name: test-skill-b
description: Test skill B
disable-model-invocation: false
user-invocable: true
---
```bash
COLLECT_ARGS=(--strict --format json)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

RESOLVED=$(${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh "${COLLECT_ARGS[@]}") || {
  echo "Base/diff collection failed; see the message above and stop." >&2
  exit 1
}

parse_review_diff_json() {
  local field="$1"
  REVIEW_DIFF_JSON="$RESOLVED" REVIEW_DIFF_FIELD="$field" python3 - <<'PY'
import json
PY
}

BASE_REF=$(parse_review_diff_json base_ref) || exit 1
BASE_BRANCH=$(parse_review_diff_json base_branch) || exit 1
MERGE_BASE=$(parse_review_diff_json merge_base) || exit 1 CHANGED_FILES=$(parse_review_diff_json changed_files) || exit 1
```
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "text_contracts": [
    {
      "name": "sample-linewise-multiline-text-contract",
      "extract_regex": "(?s)(COLLECT_ARGS=\\(--strict --format json\\).*?CHANGED_FILES=\\$\\(parse_review_diff_json changed_files\\) \\|\\| exit 1)",
      "normalizer": "linewise",
      "paths": [
        "trackbed/skills/a/SKILL.md",
        "trackbed/skills/b/SKILL.md"
      ]
    }
  ]
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"sample-linewise-multiline-text-contract"* ]] || false
  [[ "$output" == *"differs"* ]] || false
}
