#!/usr/bin/env bats
# Routing distinctness and the invocation graph between skills.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

@test "routing distinctness fails overlapping auto-invocable descriptions" {
  write_routing_skill "alpha" "Review branch changes accessibility problems report findings"
  write_routing_skill "beta" "Review branch changes accessibility problems report findings keyboard focus contrast"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "routing_distinctness": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "warn_similarity": 0.3,
    "fail_similarity": 0.6,
    "stopwords": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::error::routing distinctness: trackbed/skills/alpha/SKILL.md and trackbed/skills/beta/SKILL.md descriptions score 0.70 (fail at 0.60)"* ]] || false
  [[ "$output" == *"routing_distinctness.recorded_boundaries entry with a positive one-clause routing rule"* ]] || false
}

@test "routing distinctness records adjudicated pairs and warns on nearest neighbours" {
  write_routing_skill "alpha" "Review branch changes accessibility problems report findings"
  write_routing_skill "beta" "Review branch changes accessibility problems report findings keyboard focus contrast"
  write_routing_skill "epsilon" "Generate release notes merged pull requests"
  write_routing_skill "zeta" "Generate release notes tagged commits changelog entries"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "routing_distinctness": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "warn_similarity": 0.3,
    "fail_similarity": 0.6,
    "stopwords": [],
    "recorded_boundaries": [
      {
        "skills": [
          "trackbed/skills/alpha/SKILL.md",
          "trackbed/skills/beta/SKILL.md"
        ],
        "boundary": "Alpha audits a whole branch; beta audits one keyboard flow."
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint warnings:"* ]] || false
  [[ "$output" == *"::warning::routing distinctness: nearest-pair burndown: trackbed/skills/epsilon/SKILL.md and trackbed/skills/zeta/SKILL.md score 0.30 (warn at 0.30, fail at 0.60)"* ]] || false
  [[ "$output" != *"trackbed/skills/alpha/SKILL.md and trackbed/skills/beta/SKILL.md"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

write_invocation_skill() {
  # Frontmatter names and folders carry no prefix; prose uses the qualified name.
  local name="${1#trackbed:}"
  local body="$2"
  local disable_model_invocation="${3:-false}"
  local user_invocable="${4:-true}"
  write_file "$TMP_ROOT/trackbed/skills/$name/SKILL.md" << EOF
---
name: $name
description: Test skill.
disable-model-invocation: $disable_model_invocation
user-invocable: $user_invocable
---
$body
EOF
}

write_invocation_registry() {
  local allowlist="${1:-[]}"
  write_file "$TMP_ROOT/registry.yaml" << EOF
{
  "invocation_graph": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "scan_globs": ["trackbed/skills/*/**/*.md"],
    "allowlist": $allowlist
  }
}
EOF
}

@test "invocation graph fails a hand-off to a model-disabled skill" {
  write_invocation_skill "trackbed:test:parent" 'Then invoke `trackbed:test:child` with the plan.'
  write_invocation_skill "trackbed:test:child" "Body." true
  write_invocation_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::error::invocation graph: trackbed/skills/test:parent/SKILL.md:7 hands off to trackbed:test:child (invoke), but trackbed:test:child sets disable-model-invocation: true"* ]] || false
  [[ "$output" == *"add an invocation_graph.allowlist entry with a reason"* ]] || false
}

@test "invocation graph fails a slash command for a hidden skill" {
  write_invocation_skill "trackbed:test:parent" 'Record the rule with `/trackbed:test:child`.'
  write_invocation_skill "trackbed:test:child" "Body." false false
  write_invocation_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::error::invocation graph: trackbed/skills/test:parent/SKILL.md:7 tells the user to run /trackbed:test:child, but trackbed:test:child sets user-invocable: false"* ]] || false
}

@test "invocation graph allowlist suppresses a reasoned hand-off and warns on unused entries" {
  write_invocation_skill "trackbed:test:parent" 'Then invoke `trackbed:test:child` with the plan.'
  write_invocation_skill "trackbed:test:child" "Body." true
  write_invocation_registry '[
    {"source": "trackbed/skills/test:parent/SKILL.md", "target": "trackbed:test:child", "reason": "The user runs this step."},
    {"source": "trackbed/skills/test:parent/SKILL.md", "target": "trackbed:test:gone", "reason": "Removed skill."}
  ]'

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" != *"hands off to"* ]] || false
  [[ "$output" == *"::warning::invocation graph: allowlist entry trackbed/skills/test:parent/SKILL.md -> trackbed:test:gone matches no finding; remove it"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "deps audit hands SIW creation to the user" {
  local skill_text
  skill_text="$(cat "$BATS_TEST_DIRNAME/../skills/deps:audit/SKILL.md")"

  [[ "$skill_text" == *'Never read that skill'"'"'s `SKILL.md` and run its steps yourself.'* ]] || false
  [[ "$skill_text" != *"follow its steps inline"* ]] || false
}
