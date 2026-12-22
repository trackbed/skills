#!/usr/bin/env bats
# Frontmatter types, suite coverage, size budgets, and single-skill lint.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

make_body_lines() {
  local count="$1"
  local index
  for ((index = 1; index <= count; index++)); do
    printf '# body line %03d\n' "$index"
  done
}

@test "mechanical frontmatter regression fails" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_skill_lines": 500,
    "max_description_chars": 1024,
    "required_frontmatter": [
      "name",
      "description",
      "disable-model-invocation",
      "user-invocable"
    ],
    "allow_line_count_over": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"missing frontmatter field 'user-invocable'"* ]] || false
}

@test "mechanical frontmatter accepts every schema-declared primitive type" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
argument-hint: "[target]"
disable-model-invocation: "false"
user-invocable: true
trackbed-platforms: [claude-code, "codex"]
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical frontmatter accepts block arrays after comments and blank lines" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
trackbed-platforms:
  # Supported targets

  - claude-code
  - codex
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical frontmatter accepts an indented continued string" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description:
  Test skill continued on the next line
disable-model-invocation: false
user-invocable: true
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "single-skill lint checks decoded keys and rejects a scalar in an array field" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
  "name": test-skill
  description: Test skill
  disable-model-invocation: false
  user-invocable: true
  trackbed-platforms:
    -codex
---
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" \
    --skill "$TMP_ROOT/trackbed/skills/a/SKILL.md"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false
  [[ "$output" != *"missing frontmatter field"* ]] || false
}

@test "single-skill lint reports duplicate frontmatter keys as a parse failure" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
"description": Duplicate field
disable-model-invocation: false
user-invocable: true
---
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" \
    --skill "$TMP_ROOT/trackbed/skills/a/SKILL.md"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::error::mechanical: trackbed/skills/a/SKILL.md: Invalid frontmatter YAML: duplicate key 'description'"* ]] || false
}

@test "mechanical frontmatter rejects empty block scalar strings" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: |
disable-model-invocation: false
user-invocable: true
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'description' must be a non-empty string"* ]] || false
}

@test "mechanical frontmatter reports every invalid schema-declared primitive type" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: false
description:
argument-hint: false
disable-model-invocation: maybe
user-invocable: 0
trackbed-platforms: codex
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'name' must be a non-empty string"* ]] || false
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'description' must be a non-empty string"* ]] || false
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'argument-hint' must be a non-empty string"* ]] || false
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'disable-model-invocation' must be a boolean"* ]] || false
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'user-invocable' must be a boolean"* ]] || false
  [[ "$output" == *"skills/a/SKILL.md frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false
}

@test "mechanical frontmatter rejects non-string nodes in arrays" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
trackbed-platforms: [codex, [nested]]
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false

  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
trackbed-platforms: [codex, .5]
---
# Test
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false

  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
trackbed-platforms: [codex, 0x10]
---
# Test
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false

  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: test-skill
description: Test skill
disable-model-invocation: false
user-invocable: true
trackbed-platforms:
  - codex
  - [nested]
---
# Test
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter field 'trackbed-platforms' must be a non-empty array of non-empty strings"* ]] || false
}

@test "mechanical agent frontmatter name must match filename" {
  write_file "$TMP_ROOT/trackbed/agents/other-agent.md" << 'EOF'
---
name: sample-agent
description: Test agent
model: inherit
color: blue
---
# Test
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "agent_glob": "trackbed/agents/*.md"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"frontmatter name 'sample-agent' does not match agent filename 'other-agent'"* ]] || false
}

@test "skill contract coverage derives one suite protecting multiple skills" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "# A"
  write_minimal_skill "$TMP_ROOT/trackbed/skills/b/SKILL.md" "# B"
  write_file "$TMP_ROOT/trackbed/tests/shared-guidance.bats" << 'EOF'
#!/usr/bin/env bats
cat "$ROOT/skills/a/SKILL.md" "$ROOT/skills/b/SKILL.md"
EOF
  write_file "$TMP_ROOT/config/coverage.json" << 'EOF'
{}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "skill contract coverage fails when required configuration is missing" {
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "require_skill_contract_coverage": true
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"mechanical: skill_contract_coverage is required"* ]] || false
}

@test "skill contract coverage rejects exceptions for missing skills or suites" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "# A"
  write_file "$TMP_ROOT/trackbed/tests/guidance.bats" << 'EOF'
#!/usr/bin/env bats
cat "$ROOT/skills/a/SKILL.md"
EOF
  write_file "$TMP_ROOT/config/coverage.json" << 'EOF'
{
  "skill_contract_exceptions": [
    {
      "suite": "trackbed/tests/guidance.bats",
      "skills": ["trackbed/skills/missing/SKILL.md"],
      "kind": "indirect",
      "reason": "Builds the path at run time."
    },
    {
      "suite": "trackbed/tests/missing.bats",
      "skills": ["trackbed/skills/a/SKILL.md"],
      "kind": "indirect",
      "reason": "Builds the path at run time."
    }
  ]
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"unknown suite or skill in contract exception: trackbed/tests/guidance.bats -> trackbed/skills/missing/SKILL.md"* ]] || false
  [[ "$output" == *"unknown suite or skill in contract exception: trackbed/tests/missing.bats -> trackbed/skills/a/SKILL.md"* ]] || false
}

@test "skill contract coverage rejects non-string exception kinds" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "# A"
  write_file "$TMP_ROOT/trackbed/tests/guidance.bats" << 'EOF'
#!/usr/bin/env bats
cat "$ROOT/skills/a/SKILL.md"
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": []
  }
}
EOF

  for kind in '[]' '{}'; do
    write_file "$TMP_ROOT/config/coverage.json" << EOF
{
  "skill_contract_exceptions": [
    {
      "suite": "trackbed/tests/guidance.bats",
      "skills": ["trackbed/skills/a/SKILL.md"],
      "kind": $kind,
      "reason": "Builds the path at run time."
    }
  ]
}
EOF

    run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

    [ "$status" -eq 1 ]
    [[ "$output" == *"kind must be incidental or indirect"* ]] || false
    [[ "$output" != *"Traceback"* ]] || false
  done
}

@test "skill contract coverage rejects duplicate exceptions" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "# A"
  write_file "$TMP_ROOT/trackbed/tests/guidance.bats" << 'EOF'
#!/usr/bin/env bats
EOF
  write_file "$TMP_ROOT/config/coverage.json" << 'EOF'
{
  "skill_contract_exceptions": [
    {
      "suite": "trackbed/tests/guidance.bats",
      "skills": [
        "trackbed/skills/a/SKILL.md",
        "trackbed/skills/a/SKILL.md"
      ],
      "kind": "indirect",
      "reason": "Builds the path at run time."
    }
  ]
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"duplicate skill contract exception: trackbed/tests/guidance.bats -> trackbed/skills/a/SKILL.md"* ]] || false
}

@test "skill contract coverage requires new skills to be classified" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/new/SKILL.md" "# New"
  write_file "$TMP_ROOT/config/coverage.json" << 'EOF'
{}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"skill contract coverage is unclassified: trackbed/skills/new/SKILL.md"* ]] || false
}

@test "skill contract coverage warns for explicit mechanical-only debt" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/uncovered/SKILL.md" "# Uncovered"
  write_file "$TMP_ROOT/config/coverage.json" << 'EOF'
{}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "skill_contract_coverage": {
    "inventory": "config/coverage.json",
    "mechanical_only": [
      "trackbed/skills/uncovered/SKILL.md"
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"::warning::mechanical: skill-contract burndown: trackbed/skills/uncovered/SKILL.md has mechanical checks only"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical long-skill warning reports near-threshold candidates" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/below/SKILL.md" "$(make_body_lines 4)"
  write_minimal_skill "$TMP_ROOT/trackbed/skills/near/SKILL.md" "$(make_body_lines 6)"
  write_minimal_skill "$TMP_ROOT/trackbed/skills/high/SKILL.md" "$(make_body_lines 8)"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_skill_lines": 20,
    "warn_skill_lines": 12,
    "skill_line_report_limit": 2,
    "max_description_chars": 1024,
    "required_frontmatter": [
      "name",
      "description",
      "disable-model-invocation",
      "user-invocable"
    ],
    "allow_line_count_over": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint warnings:"* ]] || false
  [[ "$output" == *"::warning::mechanical: long-skill burndown: trackbed/skills/high/SKILL.md has 14 lines"* ]] || false
  [[ "$output" == *"::warning::mechanical: long-skill burndown: trackbed/skills/near/SKILL.md has 12 lines"* ]] || false
  [[ "$output" != *"trackbed/skills/below/SKILL.md"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical hard line budget still fails above max" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/over/SKILL.md" "$(make_body_lines 15)"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_skill_lines": 20,
    "warn_skill_lines": 12,
    "skill_line_report_limit": 2,
    "max_description_chars": 1024,
    "required_frontmatter": [
      "name",
      "description",
      "disable-model-invocation",
      "user-invocable"
    ],
    "allow_line_count_over": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::warning::mechanical: long-skill burndown: trackbed/skills/over/SKILL.md has 21 lines"* ]] || false
  [[ "$output" == *"::error::mechanical: trackbed/skills/over/SKILL.md has 21 lines, exceeds 20"* ]] || false
}

@test "mechanical description warnings are warning-only and listed past the display cap when new" {
  write_routing_skill "below" "four"
  write_routing_skill "at" "fives"
  write_routing_skill "middle" "middle"
  write_routing_skill "zeta" "another"
  write_routing_skill "alpha" "seventh"
  write_routing_skill "high" "ninechars"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_description_chars": 10,
    "warn_description_chars": 5,
    "skill_description_report_limit": 4
  }
}
EOF
  write_file "$TMP_ROOT/trackbed/config/contract-warning-baseline.json" <<< '[]'
  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint warnings:"* ]] || false
  [[ "$output" == *"::warning::New: mechanical: long-description burndown: trackbed/skills/high/SKILL.md description is 9 chars"* ]] || false
  [[ "$output" == *"::warning::New: mechanical: long-description burndown: trackbed/skills/alpha/SKILL.md description is 7 chars"* ]] || false
  [[ "$output" == *"::warning::New: mechanical: long-description burndown: trackbed/skills/zeta/SKILL.md description is 7 chars"* ]] || false
  [[ "$output" == *"::warning::New: mechanical: long-description burndown: trackbed/skills/middle/SKILL.md description is 6 chars"* ]] || false
  [[ "$output" == *"::warning::New: mechanical: long-description burndown: trackbed/skills/at/SKILL.md description is 5 chars"* ]] || false
  [[ "$output" != *"long-description burndown: trackbed/skills/below/SKILL.md"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical hard description budget still fails above max" {
  write_routing_skill "over" "ninechars"
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_description_chars": 8,
    "warn_description_chars": 5,
    "skill_description_report_limit": 2
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::warning::mechanical: long-description burndown: trackbed/skills/over/SKILL.md description is 9 chars"* ]] || false
  [[ "$output" == *"::error::mechanical: trackbed/skills/over/SKILL.md description is 9 chars, exceeds 8"* ]] || false
}

@test "mechanical file size budgets warn for baselined and new executable debt" {
  write_file "$TMP_ROOT/trackbed/scripts/baselined.py" << 'EOF'
one
two
three
four
five
six
EOF
  write_file "$TMP_ROOT/trackbed/scripts/new-tool.sh" << 'EOF'
one
two
three
four
five
six
seven
EOF
  write_file "$TMP_ROOT/trackbed/scripts/small.js" << 'EOF'
one
two
three
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "file_line_budgets": [
      {
        "name": "production code",
        "globs": ["trackbed/scripts/*"],
        "warn_lines": 5,
        "baseline": {
          "trackbed/scripts/baselined.py": 6
        },
        "excluded": []
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"::warning::mechanical: production code size baseline: trackbed/scripts/baselined.py has 6 lines (at baseline 6; warn at 5)"* ]] || false
  [[ "$output" == *"::warning::mechanical: production code size budget: unbaselined trackbed/scripts/new-tool.sh has 7 lines (warn at 5)"* ]] || false
  [[ "$output" != *"small.js"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "mechanical file size baseline reports growth without failing" {
  write_file "$TMP_ROOT/trackbed/tests/growing.bats" << 'EOF'
one
two
three
four
five
six
seven
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "mechanical": {
    "file_line_budgets": [
      {
        "name": "test code",
        "globs": ["trackbed/tests/*.bats"],
        "warn_lines": 5,
        "baseline": {
          "trackbed/tests/growing.bats": 6
        },
        "excluded": []
      }
    ]
  }
}

EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"::warning::mechanical: test code size baseline: trackbed/tests/growing.bats has 7 lines (1 line above baseline 6; warn at 5)"* ]] || false
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "--skill checks only the named SKILL.md and skips repository-wide checks" {
  write_file "$TMP_ROOT/trackbed/skills/a/SKILL.md" << 'EOF'
---
name: a
description: Skill a
disable-model-invocation: false
user-invocable: true
---
# A
line
line
EOF
  write_file "$TMP_ROOT/trackbed/skills/b/SKILL.md" << 'EOF'
---
name: b
description: Skill b
---
# B
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "required_file_contracts": [
    {"name": "missing", "paths": ["does/not/exist.md"]}
  ],
  "mechanical": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "max_skill_lines": 500,
    "warn_skill_lines": 5,
    "max_description_chars": 1024,
    "required_frontmatter": [
      "name",
      "description",
      "disable-model-invocation",
      "user-invocable"
    ],
    "allow_line_count_over": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --skill "$TMP_ROOT/trackbed/skills/a/SKILL.md"

  [ "$status" -eq 0 ]
  [ "$output" = "skill contract lint passed." ]

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --skill "$TMP_ROOT/trackbed/skills/b/SKILL.md"

  [ "$status" -eq 1 ]
  [[ "$output" == *"::error::mechanical: trackbed/skills/b/SKILL.md is missing frontmatter field 'disable-model-invocation'"* ]] || false
  [[ "$output" == *"::error::mechanical: trackbed/skills/b/SKILL.md is missing frontmatter field 'user-invocable'"* ]] || false
  [[ "$output" != *"skills/a/SKILL.md"* ]] || false
  [[ "$output" != *"does/not/exist.md"* ]] || false
}
