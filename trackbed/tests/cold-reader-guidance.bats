#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  AGENT="agents/cold-reader.md"
  CONTRACT="shared/agents/references/cold-reader.md"
  CONTRACT_PATH='${CLAUDE_PLUGIN_ROOT}/shared/agents/references/cold-reader.md'
}

@test "cold reader requests instruction omission and declares file-only tools" {
  local frontmatter
  frontmatter="$(awk 'NR == 1 { next } /^---$/ { exit } { print }' "$AGENT")"

  grep -qxF 'name: cold-reader' <<< "$frontmatter"
  grep -qxF 'omitClaudeMd: true' <<< "$frontmatter"
  grep -qxF 'tools: Read, Grep, Glob' <<< "$frontmatter"
  grep -qxF 'disallowedTools: Write, Edit, NotebookEdit' <<< "$frontmatter"
  grep -qF '**Read-only agent.**' "$AGENT"
}

@test "cold reader reads for itself and ignores memory and earlier sessions" {
  grep -qF '**Do all reading yourself.** Never launch, delegate to, or ask another agent' "$AGENT"
  assert_concepts "$AGENT" "" "another agent may receive" "project instructions" "summary"
  grep -qF 'prior reports, memory stores, earlier sessions, or anything else' "$AGENT"
  grep -qF 'Its `tools: Read, Grep, Glob` allowlist leaves it no shell, web, connector, or agent-launch tool' "$CONTRACT"
  assert_concepts "$CONTRACT" "^Launch" "written rules" "forbid delegation" "ignore those files"
}

@test "cold reader ignores instruction files its host loaded anyway" {
  grep -qF 'If your host loaded instruction files for you anyway, such as `AGENTS.md` or `CLAUDE.md` files from a project or from user settings, ignore them.' "$AGENT"
  grep -qF 'They describe how to work in some codebase, not what the material says.' "$AGENT"
}

@test "cold reader reports unreadable material instead of answering" {
  grep -qF 'Reply with `UNREADABLE: <path>` on its own line and stop.' "$AGENT"
  grep -qF 'A missing read is a failed read, not a clean result.' "$AGENT"
  grep -qF 'Count the read as failed, not clean, and record the path.' "$CONTRACT"
}

@test "cold reader launch contract covers each host and never simulates a reader" {
  grep -qF 'launch the plugin agent `trackbed:cold-reader`' "$CONTRACT"
  grep -qF 'The field needs Claude Code 2.1.271 or later' "$CONTRACT"
  grep -qF 'never fork the conversation or resume an earlier reader' "$CONTRACT"
  grep -qF 'spawn a new agent with `fork_turns="none"`, or with `fork_context: false` when the spawn tool exposes that field instead' "$CONTRACT"
  assert_concepts "$CONTRACT" '^Launch' 'Codex' 'reduced isolation' 'written rules'
  grep -qF 'and user-level ones such as `~/.codex/AGENTS.md`' "$CONTRACT"
  grep -qF 'Never simulate a cold reader in your own context.' "$CONTRACT"
  grep -qF 'no conversation history, no notes about what the author meant, no prior reports, and no expected findings' "$CONTRACT"
  grep -qF 'Apart from that Codex skill reference' "$CONTRACT"
}

@test "unknown history blocks a read while uncertain instruction exposure qualifies one" {
  assert_concepts "$CONTRACT" "When a Reader Cannot Run" "launch mode" "unknown" "skip" "record the reason"
  assert_concepts "$CONTRACT" "When a Reader Cannot Run" "reject" "fork with history" "resumed" "delegated" "extra framing"
  assert_concepts "$CONTRACT" "When a Reader Cannot Run" "unrelated tool error" "neither access nor denial"
  assert_concepts "$CONTRACT" "Record Isolation" "documented controls" "supported version" "omission" "allowlist" "cannot certify independence"
  assert_concepts "$CONTRACT" "Record Isolation" "reduced isolation" "Codex" "unknown versions" "unconfirmed tool limits" "may have loaded" "evidence of loading" "written rules"
}

@test "skills that want an outsider name the launch contract in SKILL.md" {
  local skill
  for skill in \
    "skills/code:outside-view/SKILL.md" \
    "skills/pr:generate-description/SKILL.md" \
    "skills/docs:review/SKILL.md" \
    "skills/siw:spec-audit/SKILL.md"; do
    grep -qF "$CONTRACT_PATH" "$skill" || {
      echo "missing launch contract: $skill"
      return 1
    }
  done
}

@test "outside-view raters launch as cold readers and report reduced isolation" {
  local skill="skills/code:outside-view/SKILL.md"
  local template="skills/code:outside-view/assets/report-template.md"

  grep -qF 'Launch each in-repo rater as a cold reader' "$skill"
  assert_concepts "$skill" 'Elicit' 'reduced isolation' 'qualified quorum' 'reasons' 'summary' 'visual report'
  assert_concepts "$skill" 'Summarize' 'reduced isolation' 'reasons' 'skipped'
  grep -qF 'otherwise launch them one at a time, each as a new agent' "$skill"
  grep -qF '**Rater isolation:**' "$template"
}

@test "the PR description cold read uses the agent and both Codex spawn fields" {
  local pass="skills/pr:generate-description/references/readability-pass.md"

  assert_concepts "$pass" 'Result Line' 'reduced isolation' 'same outcome line' 'outside the description'
  grep -qF 'On Claude Code that is the `trackbed:cold-reader` agent' "$pass"
  grep -qF 'On Codex, spawn it with `fork_turns="none"`, or `fork_context: false` when the spawn tool exposes that field instead' "$pass"
}

@test "github-review clarity readers keep project instructions" {
  local check="skills/pr:github-review/references/clarity-check.md"
  local skill="skills/pr:github-review/SKILL.md"

  grep -qF 'launch them as ordinary agents that keep the project'"'"'s instructions, not as the `trackbed:cold-reader` agent' "$check"
  grep -qF 'or `fork_context: false` when the spawn tool exposes that field instead' "$check"
  grep -qF '## Step 10a: Check the Draft Comments With Clarity Readers' "$skill"
  grep -qF '## 4. Two clarity readers in parallel' "$check"
  if grep -niF 'cold reader' "$skill" "$check"; then
    echo "these readers keep project instructions, so call them clarity readers, not cold readers"
    return 1
  fi
}

@test "reviewers that check project rules do not drop project instructions" {
  local path

  for path in agents/*.md; do
    [ "$path" = "$AGENT" ] && continue
    if grep -qF 'omitClaudeMd' "$path"; then
      echo "only the cold reader may drop project instructions: $path"
      return 1
    fi
  done
}

@test "the isolation probe guide keeps a run record with a row per run" {
  local guide="docs/development.md"

  grep -qxF '#### Probe Run Record' "$guide"
  grep -qF 'Add a row after every live run, passed or failed' "$guide"
  grep -qE '^\| Date +\| Claude Code +\| Model +\| `isolated` +\| `control` +\| `unreadable` +\| Notes +\|$' "$guide"
  grep -qE '^\| [0-9]{4}-[0-9]{2}-[0-9]{2} +\| [0-9]+\.[0-9]+\.[0-9]+ +\|' "$guide"
}
