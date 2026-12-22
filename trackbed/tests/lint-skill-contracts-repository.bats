#!/usr/bin/env bats
# Repository rules: hooks.json, marker manifests, source provenance, base diff scope, and epilogue headings.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

@test "malformed hooks json fails" {
  write_file "$TMP_ROOT/trackbed/hooks/hooks.json" << 'EOF'
{"hooks":
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "hooks_json": {
    "path": "trackbed/hooks/hooks.json"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"hooks json"* ]] || false
  [[ "$output" == *"invalid JSON"* ]] || false
}

@test "unknown hooks json event fails" {
  write_file "$TMP_ROOT/trackbed/hooks/hooks.json" << 'EOF'
{
  "hooks": {
    "BadEvent": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "echo ok"
          }
        ]
      }
    ]
  }
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "hooks_json": {
    "path": "trackbed/hooks/hooks.json"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"unknown event 'BadEvent'"* ]] || false
}

@test "hook entry missing command fails" {
  write_file "$TMP_ROOT/trackbed/hooks/hooks.json" << 'EOF'
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command"
          }
        ]
      }
    ]
  }
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "hooks_json": {
    "path": "trackbed/hooks/hooks.json"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"must define a non-empty command"* ]] || false
}

@test "hook command missing local plugin path fails" {
  write_file "$TMP_ROOT/trackbed/hooks/hooks.json" << 'EOF'
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "bash ${CLAUDE_PLUGIN_ROOT}/hooks/missing.sh"
          }
        ]
      }
    ]
  }
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "hooks_json": {
    "path": "trackbed/hooks/hooks.json",
    "plugin_root": "trackbed"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"command references missing path trackbed/hooks/missing.sh"* ]] || false
}

@test "marker manifest empty field fails unless allowlisted" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
    rationale: Used for test fixture.
    last_reviewed_at: 2026-06-10
    baseline_hash: ""
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "required_fields": [
      "id",
      "title",
      "rationale",
      "last_reviewed_at",
      "baseline_hash"
    ],
    "one_of_fields": [
      "url",
      "context7_library"
    ],
    "allow_empty_fields": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"marker manifest"* ]] || false
  [[ "$output" == *"empty 'baseline_hash'"* ]] || false
}

@test "marker manifest accepts exact allowlisted empty field with reason" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
    rationale: Used for test fixture.
    last_reviewed_at: 2026-06-10
    baseline_hash: ""
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "required_fields": [
      "id",
      "title",
      "rationale",
      "last_reviewed_at",
      "baseline_hash"
    ],
    "one_of_fields": [
      "url",
      "context7_library"
    ],
    "allow_empty_fields": [
      {
        "path": "trackbed/skills/a/references/sources.yaml",
        "entry_id": "source-a",
        "field": "baseline_hash",
        "reason": "Historical baseline hash debt in this fixture."
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "marker manifest rejects stale empty-field allowance" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
    rationale: Used for test fixture.
    last_reviewed_at: 2026-06-10
    baseline_hash: sha256:abc123
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "required_fields": [
      "id",
      "title",
      "rationale",
      "last_reviewed_at",
      "baseline_hash"
    ],
    "one_of_fields": [
      "url",
      "context7_library"
    ],
    "allow_empty_fields": [
      {
        "path": "trackbed/skills/a/references/sources.yaml",
        "entry_id": "source-a",
        "field": "baseline_hash",
        "reason": "Historical baseline hash debt in this fixture."
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"marker manifest"* ]] || false
  [[ "$output" == *"allow_empty_fields entry"* ]] || false
  [[ "$output" == *"does not match an empty required field"* ]] || false
}

@test "marker manifest allowlisted empty field requires reason" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
    rationale: Used for test fixture.
    last_reviewed_at: 2026-06-10
    baseline_hash: ""
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "required_fields": [
      "id",
      "title",
      "rationale",
      "last_reviewed_at",
      "baseline_hash"
    ],
    "one_of_fields": [
      "url",
      "context7_library"
    ],
    "allow_empty_fields": [
      {
        "path": "trackbed/skills/a/references/sources.yaml",
        "entry_id": "source-a",
        "field": "baseline_hash",
        "reason": ""
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"marker manifest"* ]] || false
  [[ "$output" == *"allow_empty_fields[1]"* ]] || false
  [[ "$output" == *"non-empty 'reason'"* ]] || false
}

@test "marker manifest required fields come from shared schema" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
EOF
  write_file "$TMP_ROOT/schema.json" << 'EOF'
{
  "skill_frontmatter": {
    "fields": {
      "name": {"type": "string", "required": true}
    }
  },
  "source_manifest": {
    "required_fields": [
      "id",
      "title",
      "audit_token"
    ],
    "one_of_fields": [
      "url"
    ]
  }
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "contract_schema": "schema.json",
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "allow_empty_fields": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"marker manifest"* ]] || false
  [[ "$output" == *"missing 'audit_token'"* ]] || false
}

@test "schema-backed marker manifest rejects duplicate registry field lists" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" "SIMPLICITY CHECK: minimum viable change"
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: source-a
    url: https://example.com/source-a
    title: Source A
EOF
  write_file "$TMP_ROOT/schema.json" << 'EOF'
{
  "skill_frontmatter": {
    "fields": {
      "name": {"type": "string", "required": true}
    }
  },
  "source_manifest": {
    "required_fields": ["id", "title"],
    "one_of_fields": ["url"]
  }
}
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "contract_schema": "schema.json",
  "marker_implies_manifest": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "manifest": "references/sources.yaml",
    "markers": [
      "SIMPLICITY CHECK"
    ],
    "required_fields": [
      "id"
    ],
    "allow_empty_fields": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"marker manifest"* ]] || false
  [[ "$output" == *"required_fields must come from contract_schema"* ]] || false
}

@test "source provenance rejects committed source snapshots" {
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources-snapshot/upstream.md" << 'EOF'
copied upstream body
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "source_provenance": {
    "manifest_glob": "trackbed/skills/*/references/sources.yaml",
    "forbidden_snapshot_globs": [
      "trackbed/skills/*/references/sources-snapshot"
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"committed upstream source bodies are forbidden"* ]] || false
  [[ "$output" == *"sources-snapshot"* ]] || false
}

@test "source provenance requires copied-source rights and immutable origin" {
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: copied-source
    url: https://example.com/copied
    title: Copied source
    rationale: "Copied into scripts/copied.sh."
    usage: copied
    last_reviewed_at: 2026-07-29
    baseline_hash: "sha256:abc123"
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "source_provenance": {
    "manifest_glob": "trackbed/skills/*/references/sources.yaml"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"copied entry 'copied-source' is missing non-empty 'license'"* ]] || false
  [[ "$output" == *"copied entry 'copied-source' is missing non-empty 'notice'"* ]] || false
  [[ "$output" == *"copied entry 'copied-source' is missing non-empty 'upstream_path'"* ]] || false
  [[ "$output" == *"copied entry 'copied-source' is missing an immutable upstream revision"* ]] || false
}

@test "source provenance accepts copied source with skill-local notice" {
  write_file "$TMP_ROOT/trackbed/skills/a/references/sources.yaml" << 'EOF'
sources:
  - id: copied-source
    url: https://example.com/copied
    title: Copied source
    rationale: "Copied into scripts/copied.sh."
    usage: copied
    license: MIT
    notice: references/UPSTREAM-LICENSE
    upstream_path: scripts/copied.sh
    upstream_commit: 0123456789abcdef0123456789abcdef01234567
    last_reviewed_at: 2026-07-29
    baseline_hash: "sha256:abc123"
EOF
  write_file "$TMP_ROOT/trackbed/skills/a/references/UPSTREAM-LICENSE" << 'EOF'
Upstream license notice
EOF
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "source_provenance": {
    "manifest_glob": "trackbed/skills/*/references/sources.yaml"
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "base diff scope rejects hand-rolled remote base snippets" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'```bash\nBASE_BRANCH=$(git symbolic-ref refs/remotes/origin/HEAD 2> /dev/null)\ngit fetch origin refs/heads/${BASE_BRANCH}:refs/remotes/origin/${BASE_BRANCH}\ngit merge-base "origin/${BASE_BRANCH}" HEAD\ngit diff --name-only "origin/$BASE_BRANCH"...HEAD\n```'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "base_diff_scope": {
    "paths": [
      "trackbed/skills/a/SKILL.md"
    ],
    "forbidden_patterns": [
      {
        "name": "manual-origin-head-base-detection",
        "regex": "git\\s+symbolic-ref(?:\\s+--(?:quiet|short))*\\s+refs/remotes/origin/HEAD"
      },
      {
        "name": "manual-base-fetch",
        "regex": "git\\s+fetch\\s+origin\\s+[\"']?refs/heads/(?:\\$BASE_BRANCH|\\$\\{BASE_BRANCH\\})(?::refs/remotes/origin/(?:\\$BASE_BRANCH|\\$\\{BASE_BRANCH\\}))?[\"']?"
      },
      {
        "name": "manual-origin-base-merge-base",
        "regex": "git\\s+merge-base\\s+[\"']?origin/(?:\\$BASE_BRANCH|\\$\\{BASE_BRANCH\\})[\"']?\\s+HEAD"
      },
      {
        "name": "manual-origin-base-diff",
        "regex": "git\\s+diff\\s+(?:--name-only\\s+)?[\"']?origin/(?:\\$BASE_BRANCH|\\$\\{BASE_BRANCH\\})[\"']?\\.\\.\\.HEAD"
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"base-diff-scope"* ]] || false
  [[ "$output" == *"manual-origin-head-base-detection"* ]] || false
  [[ "$output" == *"manual-base-fetch"* ]] || false
  [[ "$output" == *"manual-origin-base-merge-base"* ]] || false
  [[ "$output" == *"manual-origin-base-diff"* ]] || false
}

@test "base diff scope accepts canonical shared script snippets" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'```bash\nRESOLVED=$("${CLAUDE_PLUGIN_ROOT}/scripts/resolve-base.sh" --strict)\nRESOLVED=$("${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh" --strict)\n```'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "base_diff_scope": {
    "paths": [
      "trackbed/skills/a/SKILL.md"
    ],
    "forbidden_patterns": [
      {
        "name": "manual-origin-head-base-detection",
        "regex": "git\\s+symbolic-ref(?:\\s+--(?:quiet|short))*\\s+refs/remotes/origin/HEAD"
      },
      {
        "name": "manual-origin-base-diff",
        "regex": "git\\s+diff\\s+(?:--name-only\\s+)?[\"']?origin/(?:\\$BASE_BRANCH|\\$\\{BASE_BRANCH\\})[\"']?\\.\\.\\.HEAD"
      }
    ]
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "forbidden epilogue heading fails" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## Red Flags — STOP\n\n- never\n\n## Verification\n\n- [ ] done'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "epilogue_forbidden": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "forbidden_heading_regexes": [
      "^#{2,3}\\s+Common Rationalizations\\b",
      "^#{2,3}\\s+Red Flags\\b"
    ],
    "allowlist": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"epilogue forbidden"* ]] || false
  [[ "$output" == *"Red Flags"* ]] || false
}

@test "trimmed verification section passes epilogue check" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## Verification\n\n- [ ] the artifact exists'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "epilogue_forbidden": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "forbidden_heading_regexes": [
      "^#{2,3}\\s+Common Rationalizations\\b",
      "^#{2,3}\\s+Red Flags\\b"
    ],
    "allowlist": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

write_shipped_epilogue_registry() {
  python3 - "$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml" "$TMP_ROOT/registry.yaml" << 'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    registry = json.load(handle)
with open(sys.argv[2], "w", encoding="utf-8") as handle:
    json.dump({"epilogue_forbidden": registry["epilogue_forbidden"]}, handle)
PY
}

@test "retired epilogue names inside a heading fail with the shipped patterns" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## When To Apply — Red Flags That Mean STOP\n\n- claims\n\n## Rationalization Prevention\n\n- never'
  write_shipped_epilogue_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"epilogue forbidden"* ]] || false
  [[ "$output" == *"When To Apply — Red Flags That Mean STOP"* ]] || false
  [[ "$output" == *"Rationalization Prevention"* ]] || false
}

@test "retired epilogue names inside a heading fail with the default patterns" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## When To Apply — Red Flags That Mean STOP\n\n- claims\n\n## Rationalization Prevention\n\n- never'
  write_file "$TMP_ROOT/registry.yaml" << 'EOF'
{
  "epilogue_forbidden": {
    "skill_glob": "trackbed/skills/*/SKILL.md",
    "allowlist": []
  }
}
EOF

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 1 ]
  [[ "$output" == *"epilogue forbidden"* ]] || false
  [[ "$output" == *"When To Apply — Red Flags That Mean STOP"* ]] || false
  [[ "$output" == *"Rationalization Prevention"* ]] || false
}

@test "ordinary headings pass the broadened epilogue patterns" {
  write_minimal_skill "$TMP_ROOT/trackbed/skills/a/SKILL.md" $'## Design rationale\n\n- why\n\n## Verification\n\n- [ ] the artifact exists'
  write_shipped_epilogue_registry

  run python3 "$SCRIPT" --repo-root "$TMP_ROOT" --registry "$TMP_ROOT/registry.yaml"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}
