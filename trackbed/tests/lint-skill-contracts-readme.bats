#!/usr/bin/env bats
# README tables and the component catalog generated from skill, agent, and hook sources.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

write_reference_skill() {
  local path="$1"
  local name="$2"
  local description="$3"
  local disable_model_invocation="$4"
  local user_invocable="$5"
  local argument_hint="${6:-}"

  if [ -n "$argument_hint" ]; then
    write_file "$path" << EOF
---
name: $name
description: $description
argument-hint: $argument_hint
disable-model-invocation: $disable_model_invocation
user-invocable: $user_invocable
---
# $name
EOF
  else
    write_file "$path" << EOF
---
name: $name
description: $description
disable-model-invocation: $disable_model_invocation
user-invocable: $user_invocable
---
# $name
EOF
  fi
}

write_readme_skill_sync_registry() {
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "readme_skill_sync": {
    "readme": "README.md",
    "skills_dir": "trackbed/skills",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED SKILL ROWS -->"
  }
}
EOF
}

write_component_catalog_registry() {
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "component_catalog": {
    "path": "trackbed/docs/component-catalog.json",
    "generated_by": "trackbed/scripts/generate-component-reference.py",
    "canonical_reference": "README.md"
  },
  "readme_skill_sync": {
    "readme": "README.md",
    "skills_dir": "trackbed/skills",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED SKILL ROWS -->"
  },
  "readme_agent_sync": {
    "readme": "README.md",
    "agents_dir": "trackbed/agents",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED AGENT ROWS -->"
  },
  "readme_hook_sync": {
    "readme": "README.md",
    "hooks_json": "trackbed/hooks/hooks.json",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED HOOK ROWS -->",
    "descriptions": {
      "sample-hook": "Runs a sample hook"
    }
  }
}
EOF
}

write_component_catalog_tree() {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "false" \
    "true" \
    "[target]"
  write_reference_agent \
    "$TMP_ROOT/trackbed/agents/reviewer.md" \
    "reviewer" \
    "Reviews fixture code"
  write_hook_manifest "$TMP_ROOT/trackbed/hooks/hooks.json" "sample-hook"
  write_file "$TMP_ROOT/trackbed/hooks/sample-hook.sh" << 'EOF'
#!/usr/bin/env bash
EOF
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:sample` | User, Auto | `[target]` | Sample skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents

<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->
| Agent | Description |
| --- | --- |
| `trackbed:reviewer` | Reviews fixture code |
<!-- END SOURCE-SYNCED AGENT ROWS -->

## Hooks

<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->
| Hook | Event | Description |
| --- | --- | --- |
| `sample-hook` | PreToolUse (Bash) | Runs a sample hook |
<!-- END SOURCE-SYNCED HOOK ROWS -->
EOF
  write_component_catalog_registry
  write_fixture_frontmatter_manifest
}

write_fixture_frontmatter_manifest() {
  python3 "$BATS_TEST_DIRNAME/../scripts/generate-frontmatter-manifest.py" \
    --plugin-root "$TMP_ROOT/trackbed" --write
}

catalog_path() {
  printf '%s\n' "$TMP_ROOT/trackbed/docs/component-catalog.json"
}

write_reference_agent() {
  local path="$1"
  local name="$2"
  local description="$3"

  write_file "$path" << EOF
---
name: $name
description: $description
model: opus
color: green
---
# $name
EOF
}

write_hook_manifest() {
  local path="$1"
  local hook_name="$2"
  local event="${3:-PreToolUse}"
  local matcher="${4:-Bash}"

  if [ -n "$matcher" ]; then
    write_file "$path" << EOF
{
  "hooks": {
    "$event": [
      {
        "matcher": "$matcher",
        "hooks": [
          {
            "type": "command",
            "command": "bash \${CLAUDE_PLUGIN_ROOT}/hooks/$hook_name.sh"
          }
        ]
      }
    ]
  }
}
EOF
  else
    write_file "$path" << EOF
{
  "hooks": {
    "$event": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash \${CLAUDE_PLUGIN_ROOT}/hooks/$hook_name.sh"
          }
        ]
      }
    ]
  }
}
EOF
  fi
}

@test "readme skill sync accepts source-generated frontmatter rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "false" \
    "true" \
    "[target]"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:sample` | User, Auto | `[target]` | Sample skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "readme skill sync normalizes quoted boolean frontmatter rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/hidden/SKILL.md" \
    "hidden" \
    "Hidden quoted skill" \
    '"true"' \
    '"false"'
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/user-only/SKILL.md" \
    "user-only" \
    "User-only quoted skill" \
    '"true"' \
    '"true"' \
    "[target]"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `trackbed:hidden` | Hidden | — | Hidden quoted skill |
| `/trackbed:user-only` | User | `[target]` | User-only quoted skill |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "readme skill sync catches invocation arguments and description drift" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "false" \
    "true" \
    "[target]"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:sample` | User | — | Stale copied description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme skill sync"* ]] || false
  [[ "$output" == *"invocation differs from SKILL.md frontmatter"* ]] || false
  [[ "$output" == *"arguments differs from SKILL.md frontmatter"* ]] || false
  [[ "$output" == *"description differs from SKILL.md frontmatter"* ]] || false
}

@test "readme skill sync uses frontmatter fields from shared schema" {
  write_file "$TMP_ROOT/trackbed/skills/custom/SKILL.md" << 'EOF'
---
name: custom
description: Custom schema skill
prompt: "[topic]"
no-ai: true
manual: true
---
# trackbed:custom
EOF
  write_file "$TMP_ROOT/schema.json" << 'EOF'
{
  "skill_frontmatter": {
    "fields": {
      "name": {"type": "string", "required": true},
      "description": {"type": "string", "required": true},
      "prompt": {
        "type": "string",
        "required": false,
        "loader_property": "argumentHint"
      },
      "no-ai": {
        "type": "boolean",
        "required": true,
        "loader_property": "disableModelInvocation"
      },
      "manual": {
        "type": "boolean",
        "required": true,
        "loader_property": "userInvocable"
      }
    }
  },
  "source_manifest": {
    "required_fields": [],
    "one_of_fields": []
  }
}
EOF
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:custom` | User | `[topic]` | Custom schema skill |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "contract_schema": "schema.json",
  "readme_skill_sync": {
    "readme": "README.md",
    "skills_dir": "trackbed/skills",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED SKILL ROWS -->"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "component reference generator check reports drift and write syncs rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "false" \
    "true" \
    "[target]"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:sample` | User | — | Stale copied description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry
  write_fixture_frontmatter_manifest
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "A different source description" \
    "true" \
    "true"

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --check

  [ "$status" -eq 1 ]
  [[ "$output" == *"component reference sync check failed:"* ]] || false
  [[ "$output" == *"run python3 trackbed/scripts/generate-component-reference.py --write"* ]] || false

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write

  [ "$status" -eq 0 ]
  [[ "$output" == *"updated README.md component reference rows."* ]] || false
  [[ "$(cat "$TMP_ROOT/README.md")" == *"| \`/trackbed:sample\` | User, Auto | \`[target]\` | Sample skill description |"* ]] || false
}

@test "component reference generator check rejects ghost skill rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/real/SKILL.md" \
    "real" \
    "Real skill description" \
    "false" \
    "true"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:real` | User, Auto | — | Real skill description |
| `/trackbed:ghost` | User | — | Ghost skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry
  write_fixture_frontmatter_manifest

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --check

  [ "$status" -eq 1 ]
  [[ "$output" == *"component reference sync failed:"* ]] || false
  [[ "$output" == *"documents 'trackbed:ghost'"* ]] || false
  [[ "$output" == *"does not exist"* ]] || false
}

@test "readme agent sync catches missing source agent rows" {
  write_reference_agent \
    "$TMP_ROOT/trackbed/agents/reviewer.md" \
    "reviewer" \
    "Reviews fixture code"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Agents

<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->
| Agent | Description |
| --- | --- |
<!-- END SOURCE-SYNCED AGENT ROWS -->
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "readme_agent_sync": {
    "readme": "README.md",
    "agents_dir": "trackbed/agents",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED AGENT ROWS -->"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme agent sync"* ]] || false
  [[ "$output" == *"missing agent 'trackbed:reviewer'"* ]] || false
}

@test "readme hook sync catches missing hook rows" {
  write_hook_manifest "$TMP_ROOT/trackbed/hooks/hooks.json" "sample-hook"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Hooks

<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->
| Hook | Event | Description |
| --- | --- | --- |
<!-- END SOURCE-SYNCED HOOK ROWS -->
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "readme_hook_sync": {
    "readme": "README.md",
    "hooks_json": "trackbed/hooks/hooks.json",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED HOOK ROWS -->",
    "descriptions": {
      "sample-hook": "Runs a sample hook"
    }
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme hook sync"* ]] || false
  [[ "$output" == *"missing hook 'sample-hook'"* ]] || false
}

@test "component reference generator writes agent and hook rows" {
  write_reference_agent \
    "$TMP_ROOT/trackbed/agents/reviewer.md" \
    "reviewer" \
    "Reviews fixture code"
  write_hook_manifest "$TMP_ROOT/trackbed/hooks/hooks.json" "sample-hook" "PostToolUse" "Write|Edit"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Fixture

## Agents

<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->
| Agent | Description |
| --- | --- |
<!-- END SOURCE-SYNCED AGENT ROWS -->

## Hooks

<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->
| Hook | Event | Description |
| --- | --- | --- |
<!-- END SOURCE-SYNCED HOOK ROWS -->
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "readme_agent_sync": {
    "readme": "README.md",
    "agents_dir": "trackbed/agents",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED AGENT ROWS -->"
  },
  "readme_hook_sync": {
    "readme": "README.md",
    "hooks_json": "trackbed/hooks/hooks.json",
    "start_marker": "<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->",
    "end_marker": "<!-- END SOURCE-SYNCED HOOK ROWS -->",
    "descriptions": {
      "sample-hook": "Runs a sample hook"
    }
  }
}
EOF

  write_fixture_frontmatter_manifest

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write

  [ "$status" -eq 0 ]
  [[ "$output" == *"updated README.md component reference rows."* ]] || false
  [[ "$(cat "$TMP_ROOT/README.md")" == *"| \`trackbed:reviewer\` | Reviews fixture code |"* ]] || false
  [[ "$(cat "$TMP_ROOT/README.md")" == *"| \`sample-hook\` | PostToolUse (Write\\|Edit) | Runs a sample hook |"* ]] || false
}

@test "real component catalog stays synchronized with the current tree" {
  run python3 "$COMPONENT_GENERATOR" --check

  [ "$status" -eq 0 ]
  [[ "$output" == *"component reference docs are in sync."* ]] || false
}

@test "component catalog indexes every component type by name and source path" {
  write_component_catalog_tree
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "true" \
    "true" \
    "[target]"

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write

  [ "$status" -eq 0 ]
  [[ "$output" == *"updated trackbed/docs/component-catalog.json component catalog."* ]] || false

  run python3 -c '
import json, sys
document = json.load(open(sys.argv[1], encoding="utf-8"))
print(document["canonical_reference"])
print(document["generated_by"])
print(json.dumps(document["skills"]))
print(json.dumps(document["agents"]))
print(json.dumps(document["hooks"]))
' "$(catalog_path)"

  [ "$status" -eq 0 ]
  [[ "$output" == *"README.md"* ]] || false
  [[ "$output" == *"trackbed/scripts/generate-component-reference.py"* ]] || false
  [[ "$output" == *'{"name": "trackbed:sample", "invocation": "User, Auto", "path": "trackbed/skills/sample/SKILL.md"}'* ]] || false
  [[ "$output" == *'{"name": "trackbed:reviewer", "path": "trackbed/agents/reviewer.md"}'* ]] || false
  [[ "$output" == *'{"name": "sample-hook", "event": "PreToolUse (Bash)", "path": "trackbed/hooks/sample-hook.sh"}'* ]] || false

  # No component description is copied into the catalog; the README stays canonical.
  ! grep -qF "Sample skill description" "$(catalog_path)" || false
  ! grep -qF "Reviews fixture code" "$(catalog_path)" || false
  ! grep -qF "Runs a sample hook" "$(catalog_path)" || false
}

@test "component generator normalizes supported invocation scalars in README and catalog" {
  write_component_catalog_tree
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    '"true" # User invocation only' \
    'true' \
    "[target]"
  write_fixture_frontmatter_manifest

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]
  grep -qF '| `/trackbed:sample` | User | `[target]` | Sample skill description |' "$TMP_ROOT/README.md"
  run python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["skills"][0]["invocation"])' "$(catalog_path)"
  [ "$status" -eq 0 ]
  [ "$output" = "User" ]

  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    $'|-\n  true' \
    '"\x66alse" # Not in slash menu' \
    "[target]"
  write_fixture_frontmatter_manifest

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]
  grep -qF '| `trackbed:sample` | Hidden | — | Sample skill description |' "$TMP_ROOT/README.md"
  run python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["skills"][0]["invocation"])' "$(catalog_path)"
  [ "$status" -eq 0 ]
  [ "$output" = "Hidden" ]

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --check
  [ "$status" -eq 0 ]
}

@test "component catalog generation is idempotent" {
  write_component_catalog_tree

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]
  cp "$(catalog_path)" "$TMP_ROOT/first-pass.json"

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]
  [[ "$output" == *"component reference docs are in sync."* ]] || false
  cmp "$TMP_ROOT/first-pass.json" "$(catalog_path)"

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"component reference docs are in sync."* ]] || false
}

@test "component catalog lint reports a missing catalog artifact" {
  write_component_catalog_tree

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"component catalog: registered path is missing: trackbed/docs/component-catalog.json"* ]] || false
}

@test "component catalog lint reports added and removed component drift" {
  write_component_catalog_tree
  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"
  [ "$status" -eq 0 ]

  write_reference_agent \
    "$TMP_ROOT/trackbed/agents/auditor.md" \
    "auditor" \
    "Audits fixture code"

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"
  [ "$status" -eq 1 ]
  [[ "$output" == *"component catalog: trackbed/docs/component-catalog.json is stale"* ]] || false
  [[ "$output" == *"run python3 trackbed/scripts/generate-component-reference.py --write"* ]] || false

  rm "$TMP_ROOT/trackbed/agents/auditor.md"
  rm -r "$TMP_ROOT/trackbed/skills/sample"

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"
  [ "$status" -eq 1 ]
  [[ "$output" == *"component catalog: trackbed/docs/component-catalog.json is stale"* ]] || false
}

@test "component catalog rejects an emitted component path that does not exist" {
  write_component_catalog_tree
  rm "$TMP_ROOT/trackbed/hooks/sample-hook.sh"

  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write

  [ "$status" -eq 1 ]
  [[ "$output" == *"component reference sync failed:"* ]] || false
  [[ "$output" == *"would document 'sample-hook' at missing path trackbed/hooks/sample-hook.sh"* ]] || false
  [ ! -f "$(catalog_path)" ]
}

@test "component catalog defers once to the readme sync checks on broken source metadata" {
  write_component_catalog_tree
  run python3 "$COMPONENT_GENERATOR" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml" --write
  [ "$status" -eq 0 ]

  write_file "$TMP_ROOT/trackbed/skills/broken/SKILL.md" << 'EOF'
# trackbed:broken without frontmatter
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme skill sync: trackbed/skills/broken/SKILL.md is missing YAML frontmatter"* ]] || false
  [[ "$output" == *"component catalog: cannot generate trackbed/docs/component-catalog.json until component source metadata is valid"* ]] || false

  # The catalog defers to the owning check instead of repeating its diagnostics.
  [ "$(grep -c "readme skill sync: .* is missing YAML frontmatter" <<< "$output")" -eq 1 ]
  [ "$(grep -c "^::error::component catalog:" <<< "$output")" -eq 1 ]
}

@test "component catalog requires the readme sync configs it is generated from" {
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "component_catalog": {
    "path": "trackbed/docs/component-catalog.json"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"is generated from README sync metadata"* ]] || false
  [[ "$output" == *"readme_skill_sync"* ]] || false
  [[ "$output" == *"readme_agent_sync"* ]] || false
  [[ "$output" == *"readme_hook_sync"* ]] || false
}

@test "skill directory missing from readme fails" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/sample/SKILL.md" \
    "sample" \
    "Sample skill description" \
    "false" \
    "true"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Test README

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme skill sync"* ]] || false
  [[ "$output" == *"missing skill 'trackbed:sample'"* ]] || false
}

@test "readme sync requires exact documented skill rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/qa/SKILL.md" \
    "qa" \
    "QA skill description" \
    "false" \
    "true"
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/qa:intake/SKILL.md" \
    "qa:intake" \
    "QA intake skill description" \
    "true" \
    "true"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Test README

Try /trackbed:qa for live checks.

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:qa:intake` | User | — | QA intake skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"readme skill sync"* ]] || false
  [[ "$output" == *"missing skill 'trackbed:qa'"* ]] || false
}

@test "readme sync accepts background skill rows but ignores agent rows" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/background/SKILL.md" \
    "background" \
    "Background skill description" \
    "false" \
    "false"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Test README

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

### Background Skills

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `trackbed:background` | Background | — | Background skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents

| Agent | Description |
| --- | --- |
| `trackbed:missing-agent` | Agent, not a skill. |
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "readme ghost skill fails" {
  write_reference_skill \
    "$TMP_ROOT/trackbed/skills/real/SKILL.md" \
    "real" \
    "Real skill description" \
    "false" \
    "true"
  write_file "$TMP_ROOT/README.md" << 'EOF'
# Test README

## Skills

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:real` | User, Auto | — | Real skill description |
| `/trackbed:ghost` | User | — | Ghost skill description |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents
EOF
  write_readme_skill_sync_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"documents 'trackbed:ghost'"* ]] || false
  [[ "$output" == *"does not exist"* ]] || false
}
