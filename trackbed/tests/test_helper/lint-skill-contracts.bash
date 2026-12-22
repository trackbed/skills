#!/bin/bash
# Shared fixtures for the lint-skill-contracts-*.bats suites. Load it after common.bash.

# Each suite reads the paths it needs.
# shellcheck disable=SC2034
setup() {
  TMP_ROOT="$(mktemp -d)"
  SCRIPT="$BATS_TEST_DIRNAME/../scripts/lint-skill-contracts.py"
  COMPONENT_GENERATOR="$BATS_TEST_DIRNAME/../scripts/generate-component-reference.py"
  RESERVATION_HELPER="$BATS_TEST_DIRNAME/../scripts/siw-issue-reservation.sh"
}

teardown() {
  rm -rf "$TMP_ROOT"
}

write_minimal_skill() {
  local path="$1"
  local body="$2"
  write_file "$path" <<EOF
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
---
$body
EOF
}

write_routing_skill() {
  # Frontmatter names and folders carry no prefix; prose uses the qualified name.
  local name="${1#trackbed:}"
  local description="$2"
  local disable_model_invocation="${3:-false}"
  write_file "$TMP_ROOT/trackbed/skills/$name/SKILL.md" << EOF
---
name: $name
"description": $description
disable-model-invocation: $disable_model_invocation
user-invocable: true
---
Body.
EOF
}
