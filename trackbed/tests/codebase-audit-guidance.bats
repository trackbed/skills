#!/usr/bin/env bats
#
# Guidance contracts for the codebase audit family. The skills are LLM-driven
# prose, so these tests check the concepts each cost, safety, and report rule must
# name, and keep machine-read text literal.

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  REFACTOR_SKILL="skills/code:refactor-opportunities/SKILL.md"
  RANKED_MODE="skills/code:refactor-opportunities/references/ranked-mode.md"
  AUDIT_WORKFLOW="skills/code:refactor-opportunities/references/audit-workflow.md"
  AUDIT_RUBRIC="skills/code:refactor-opportunities/references/audit-rubric.md"
  AUDIT_TEMPLATE="skills/code:refactor-opportunities/assets/weakness-report-template.md"
  CONVERGENCE_POLICY="skills/pr:review-convergence/references/review-convergence.md"
}

@test "refactor opportunities advertises ranked mode and keeps it user-only" {
  grep -qF -- '--ranked' <(sed -n '/^argument-hint:/p' "$REFACTOR_SKILL")
  grep -qxF 'disable-model-invocation: false' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "^Inputs" "\`--ranked\` only when|\`--ranked\` only if" "own message" "explicitly asked" "model-initiated" "stop before launching any agent"
  grep -qF 'must never add `--ranked`' "$REFACTOR_SKILL"
  grep -qF 'read `references/ranked-mode.md` now' "$REFACTOR_SKILL"
}

@test "review convergence passes only the PR scope to the refactor gate" {
  grep -qF 'invoke `trackbed:code:refactor-opportunities` with `pr`' "$CONVERGENCE_POLICY"
  run grep -qF -- '--ranked' "$CONVERGENCE_POLICY"
  [ "$status" -eq 1 ]
}

@test "ranked mode keeps the weakness report contract" {
  grep -qF 'CODEBASE_WEAKNESS_REPORT.md' "$RANKED_MODE"
  grep -qF 'Assign stable IDs `WA-001`, `WA-002`, ... after sorting.' "$AUDIT_WORKFLOW"
  assert_concepts "$AUDIT_WORKFLOW" "Caller Handoff" "--max-findings N" "default is \`20\`" "cap at \`30\`" "unless the user explicitly asks"
  assert_concepts "$AUDIT_WORKFLOW" "Cross-Validate" "nine-reviewer" "at least seven" "quorum is not met" "stop without writing the report"
  assert_concepts "$RANKED_MODE" "Ranked Weakness Audit Adapter" "full, path, or feature scopes" "\`pr\` scope" "stop"
  grep -qF 'Agent Teams are not required' "$RANKED_MODE"
  grep -qF 'Re-run with --ranked --solo for the lower-coverage fallback.' "$RANKED_MODE"
  grep -qF 'End the run with `Agents launched: N`' "$AUDIT_WORKFLOW"
  grep -qF '**Challenge reviewer**' "$AUDIT_WORKFLOW"
  grep -qF 'priority_score = (impact * 3) + (confidence * 2) + breadth + urgency + leverage + effort' "$AUDIT_RUBRIC"
  local heading
  for heading in '### WA-001: {Finding title}' '## Top Weaknesses' '## Cross-Cutting Themes' \
    '## Filtered Candidates and Near Misses' '## Impressions (Unverified)' '## Coverage Notes' '## Team Review'; do
    grep -qF "$heading" "$AUDIT_TEMPLATE"
  done
}

@test "ranked mode uses the skill-local workflow rubric and report schema" {
  local resource
  for resource in "$AUDIT_WORKFLOW" "$AUDIT_RUBRIC" "$AUDIT_TEMPLATE"; do
    grep -qF "\`${resource#skills/code:refactor-opportunities/}\`" "$REFACTOR_SKILL"
    [ -f "$resource" ]
  done
  grep -qF '`references/audit-workflow.md`' "$RANKED_MODE"
  assert_required_text "$AUDIT_WORKFLOW" '`references/audit-rubric.md`'
  assert_required_text "$AUDIT_WORKFLOW" '`assets/weakness-report-template.md`'
  [ ! -e skills/code:refactor-opportunities/references/ranked-rubric.md ]
  [ ! -e skills/code:refactor-opportunities/assets/ranked-report-template.md ]
}

@test "ranked adapter preserves mode gates and rejection handling" {
  grep -qF 'Reject `--team`' "$RANKED_MODE"
  grep -qF 'Phase 3 steps 4-5' "$RANKED_MODE"
  grep -qF 'before final ranking' "$RANKED_MODE"
  grep -qF 'Phase 4 step 9' "$RANKED_MODE"
  grep -qF 'Run this section only when `AUDIT_MODE=team`' "$AUDIT_WORKFLOW"
  assert_concepts "$AUDIT_WORKFLOW" "Solo Fallback" "only when \`AUDIT_MODE=solo\`|only if \`AUDIT_MODE=solo\`" "launch no reviewers"
}

@test "ADR filters keep a finding whose ADR the code has drifted from" {
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "no longer follows" "cannot settle a finding" "before dropping" "keep the finding"
  grep -qF '`_"code has drifted from ADR-NNNN at <file:line> — the record or the code is wrong"_`' "$REFACTOR_SKILL"
  assert_concepts "$RANKED_MODE" "Shared Workflow" "keep a finding" "ADR" "drifted" "drift named"
  assert_concepts "$AUDIT_WORKFLOW" "Cross-Validate" "contradicts accepted ADRs" "only when|only if" "no longer follows the ADR" "name that drift"
  assert_concepts "$AUDIT_WORKFLOW" "Filter Hard" "accepted ADR" "only while the code still follows it" "drifted" "keep the issue"
  grep -qF 'id: shadcn-improve-audit-playbook' "skills/code:refactor-opportunities/references/sources.yaml"
}

@test "ranked mode preserves the explicit history baseline" {
  grep -qF '[--ranked [--solo] [--output <path>] [--max-findings N] [--base <ref>]]' <(sed -n '/^argument-hint:/p' "$REFACTOR_SKILL")
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "explicit \`--base <ref>\`" "git rev-parse --verify" "before scope scanning" "stop if it cannot be resolved"
  grep -qF 'store it as `HISTORY_BASE_REF`' "$REFACTOR_SKILL"
  grep -qF '"${HISTORY_BASE_REF:-HEAD}"' "$REFACTOR_SKILL"
  assert_concepts "$RANKED_MODE" "Ranked Weakness Audit Adapter" "\`HISTORY_BASE_REF\`" "churn" "co-change" "history signals" "never changes the ranked file scope|does not change the ranked file scope"
}

@test "refactor opportunities prepares a scan for a planned change with --for" {
  grep -qF '[--for <spec-file | description>]' <(sed -n '/^argument-hint:/p' "$REFACTOR_SKILL")
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "remove \`--for <value>\`" "first" "never feeds the scope rules|does not feed the scope rules"
  grep -qF '`--for prepares a full, path, or feature scan for a planned change; drop pr or --ranked, or drop --for.`' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "only a single path-shaped token" "no spaces" "does not resolve" "clarification" "any other value" "description"
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "\`--for\` run" "prioritize" "\`CHANGE_TARGETS\`" "\`HOT_SPOTS\`" "commit counts"
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "\`--for\`" "\`CO_CHANGE\`" "pairs" "\`CHANGE_TARGETS\`" "first"
  grep -qF 'the `PLANNED_CHANGE` text with `--for`' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 2" "PLANNED_CHANGE" "Change relevance" "every finding|each finding" "NOTICED BUT NOT TOUCHING" "\`Why skipping: does not ease the planned change\`"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "\`PLANNED_CHANGE\` set" "change relevance gate" "\`Noticed But Not Touching\`" "none survive|nothing survives" "needs no preparatory refactor"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "relevance gate" "before severity" "without \`--for\`" "skip this step"
  assert_concepts "skills/code:refactor-opportunities/references/checklist.md" "Refactor Opportunity Checklist" "change relevance" "only when the caller set \`PLANNED_CHANGE\`|only if the caller set \`PLANNED_CHANGE\`" "how the fix eases"
  assert_concepts "skills/code:refactor-opportunities/assets/report-template.md" "^Fixes" "--for" "\`Change Relevance\` column" "instead" "every active finding|each active finding"
}

@test "refactor opportunities defines the Rule of 500 once and lets every scope find nothing worth changing" {
  local template="skills/code:refactor-opportunities/assets/report-template.md"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "edit size" "call sites included|including call sites" "over **500 lines**|more than **500 lines**" "automation candidate" "codemod" "instead of manual"
  grep -qF '9. **Rule of 500 — automation trigger.**' "$REFACTOR_SKILL"
  grep -qF 'Flags themes whose fix edits over 500 lines as automation candidates.' "$REFACTOR_SKILL"
  assert_concepts "$template" "^Fixes" "edit size" "Phase 3 Rule of 500" "automation-candidate mark"
  [ "$(cat "$REFACTOR_SKILL" "$template" | grep -c 'edit size\*\* is')" -eq 1 ]
  run grep -niE '≥ ?500|500 or more|exceeds \**500|combined (line count|lines|blast radius)' "$REFACTOR_SKILL" "$template"
  [ "$status" -eq 1 ] || {
    echo "$output"
    false
  }

  assert_concepts "$REFACTOR_SKILL" "Phase 3" "anything is worth changing" "every scope" "no finding or deepening candidate survives" "LOW confidence" "never promote|do not promote"
  grep -qF 'Why skipping: low confidence' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "step 6 found nothing worth changing" "one plain line" "trigger" "skip the Phase 4 step 10 hand-off"
  assert_concepts "$template" "Executive Summary" "nothing worth changing" "every scope" "no finding or deepening candidate survived" "LOW confidence" "in place of the summary"

  assert_concepts "$REFACTOR_SKILL" "Phase 4" "without \`--for\`" "end the summary with one line" "before the step 10"
  grep -qF 'rerun with --for <spec-file | description>.' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "^Inputs" "\`--for\`" "requests such as" "hard-to-test module" "first tests"
  grep -qF 'Phase 3 step 9' "skills/code:refactor-opportunities/references/sources.yaml"
}

@test "refactor opportunities hands off one chosen item and never blocks a calling skill" {
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "hand off one item" "unless another skill invoked this one" "do not design or implement|never design or implement" "## Report Provenance" "not the whole report"
  grep -qF '`trackbed:discovery:interview --decision-tree`' "$REFACTOR_SKILL"
  grep -qF '`trackbed:code:api-design --design-twice`' "$REFACTOR_SKILL"
  grep -qF '`/trackbed:linear:breakdown-findings`' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "schedule for later" "## Report Provenance" "followed by" "## Breakdown-Ready Finding Data" "as the source"
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "schedule every remaining item" "breakdown skill" "whole report"
  grep -qF '9. **Close the rejection loop.**' "$REFACTOR_SKILL"
  assert_concepts "$RANKED_MODE" "Shared Workflow" "Phase 4 step 10" "\`WA-NNN\` IDs" "hand off one item"
}

@test "refactor opportunities traces implicit state machines through one skill-local method" {
  local method="skills/code:refactor-opportunities/references/implicit-state-machines.md"
  local checklist="skills/code:refactor-opportunities/references/checklist.md"
  local template="skills/code:refactor-opportunities/assets/report-template.md"
  local shape
  [ -f "$method" ]
  assert_concepts "$method" "Definition" "implicit state machine" "value" "combination of values"
  for shape in 'A terminal state can be left.' 'A queued state has no exit.' \
    "Delayed work doesn't re-check its assumptions." 'An owner exists but writers bypass it.' \
    "Fields that belong to a state don't move with it." 'Two machines on one record have no shared rule.' \
    'A copy is kept in sync by hand.' 'One condition is restated in many places, with differences.' \
    'Check-then-act races and repeated actions.' 'Client flows disagree, or reset at the wrong time.' \
    'Old records are missing the field.'; do
    grep -qF "**$shape**" "$method"
  done
  [ "$(sed -n '/^## Risk Shapes$/,/^## /p' "$method" | grep -cE '^[0-9]+\. \*\*')" -eq 11 ]
  assert_concepts "$method" "Evidence Bar" "no shape applies to" "not a finding" "exception" "no owner" "planned change adds a writer or state"
  assert_concepts "$method" "Fix Direction" "do not introduce|never introduce" "state-machine library" "repository" "already use"

  grep -qxF '## 11. Implicit State Machines' "$checklist"
  grep -qF '`references/implicit-state-machines.md`' "$checklist"
  assert_concepts "$checklist" "Implicit State Machines" "PR scope" "check only whether|only check whether" "risk shape"

  grep -qF 'refactoring candidates and implicit state machines.' <(sed -n '/^description:/p' "$REFACTOR_SKILL")
  assert_concepts "$REFACTOR_SKILL" "Phase 2" "Agent 5 — State & Lifecycle" "category 11" "full, path, and feature scopes" "\`references/implicit-state-machines.md\`" "across the whole scope" "\`--for\`" "state the planned change adds to or writes"
  assert_concepts "$REFACTOR_SKILL" "Phase 2" "PR scope" "skip Agent 5" "Agent 2" "same method path" "no extra agent"
  grep -qF "Category 11's PR checks are the exception" "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "category 11 PR-check findings active" "even when|even if" "owner or readers" "left unchanged"
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "category 11 findings" "recording fields" "State Machines section" "as well as the severity tables"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "category 11 machine" "one location" "however many writers"
  assert_concepts "$REFACTOR_SKILL" "Phase 4" "category 11 item" "State Machines block" "writers" "proposed owner" "carry over"
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "references/implicit-state-machines.md" "Correctness & invariants reviewer" "state transitions"
  local reread decide
  reread=$(grep -nF 'Re-read the writer and guard behind each category 11 finding rated high' "$REFACTOR_SKILL" | cut -d: -f1)
  decide=$(grep -nF '6. **Decide whether anything is worth changing.**' "$REFACTOR_SKILL" | cut -d: -f1)
  [ -n "$reread" ] && [ -n "$decide" ] && [ "$reread" -lt "$decide" ]

  grep -qxF '## State Machines' "$template"
  grep -qF 'Inventory: N candidates found, M traced, K with a risk.' "$template"
  assert_concepts "$RANKED_MODE" "Shared Workflow" "implicit-state-machine method" "Correctness & invariants reviewer" "state transitions" "writers and owner in its evidence"
}

@test "weakness audit is retired and its consumers route to ranked mode" {
  [ ! -e "skills/kramme:code:weakness-audit" ]
  run grep -rqF 'weakness-audit' skills shared
  [ "$status" -eq 1 ]
  grep -qF '/trackbed:code:refactor-opportunities --ranked' "skills/code:outside-view/SKILL.md"
  grep -qF 'trackbed:code:refactor-opportunities --ranked' "skills/code:outside-view/assets/report-template.md"
  grep -qF '$trackbed:code:refactor-opportunities --ranked' "shared/findings/references/findings-intake.md"
  grep -qF 'trackbed:code:refactor-opportunities --ranked' "skills/discovery:strategic-inquiry/SKILL.md"
  grep -qF '`/kramme:code:weakness-audit` → `/trackbed:code:refactor-opportunities --ranked`' ../README.md
  run python3 - "shared/workflow-artifacts/references/workflow-artifacts.json" << 'PY'
import json
import pathlib
import sys

entries = [
    entry
    for entry in json.loads(pathlib.Path(sys.argv[1]).read_text())["artifacts"]
    if entry["path"] == "CODEBASE_WEAKNESS_REPORT.md" and "cleanup" in entry
]
ok = len(entries) == 1 and entries[0]["producer"] == "trackbed:code:refactor-opportunities"
raise SystemExit(0 if ok else "CODEBASE_WEAKNESS_REPORT.md must have one entry produced by refactor-opportunities")
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared breakdown-ready schema defines provenance, required fields, and scales" {
  local schema="shared/findings/references/breakdown-ready-findings.md"
  local phrase
  for phrase in '## Report Provenance' '## Breakdown-Ready Finding Data' '**Scanned commit:**' '**Base branch:**' \
    '**Generated:**' '**Severity:**' '**Confidence:**' '**Locations:**' '**Evidence:**' '**Suggested fix:**' \
    '**Effort:**' 'Schema: `breakdown-ready-findings v1`.' \
    '| `trackbed:code:agent-readiness` | Critical / Important / Suggestion | critical / high / suggestion |'; do
    grep -qF -- "$phrase" "$schema"
  done
}

@test "audit producers name the shared schema and emit both sections" {
  local schema_path='${CLAUDE_PLUGIN_ROOT}/shared/findings/references/breakdown-ready-findings.md'
  local skill template
  for skill in code:refactor-opportunities code:agent-readiness code:outside-view; do
    grep -qF "$schema_path" "skills/$skill/SKILL.md"
  done
  for template in \
    "skills/code:refactor-opportunities/assets/report-template.md" \
    "$AUDIT_TEMPLATE" \
    "skills/code:agent-readiness/assets/audit-report.md" \
    "skills/code:outside-view/assets/report-template.md"; do
    grep -qF '## Report Provenance' "$template"
    grep -qF '## Breakdown-Ready Finding Data' "$template"
  done
  grep -qF '### RO-001:' "skills/code:refactor-opportunities/assets/report-template.md"
  run grep -qF '## Detailed Findings' "$AUDIT_TEMPLATE"
  [ "$status" -eq 1 ]
  grep -qF 'Suggested fix:' "skills/code:agent-readiness/references/dimension-agent.md"
  run grep -qF 'Findings (with IDs, severity, details)' "skills/code:agent-readiness/SKILL.md"
  [ "$status" -eq 1 ]
}

@test "both breakdown intakes read the shared schema, provenance, and the dependency audit" {
  local schema_path='${CLAUDE_PLUGIN_ROOT}/shared/findings/references/breakdown-ready-findings.md'
  local skill
  for skill in code:breakdown-findings linear:breakdown-findings; do
    grep -qF "$schema_path" "skills/$skill/SKILL.md"
    grep -qF '${CLAUDE_PLUGIN_ROOT}/shared/findings/references/findings-intake.md' "skills/$skill/references/source-intake.md"
  done
  grep -qF "$schema_path" "shared/findings/references/findings-intake.md"
  grep -qF '## Report Provenance' "shared/findings/references/findings-intake.md"
  grep -qF '`DEPENDENCY_AUDIT.md`' "shared/findings/references/findings-intake.md"
  grep -qxF 'DEPENDENCY_AUDIT.md' hooks/confirm-review-artifacts.txt
}

@test "breakdown provenance handles non-git reports and dirty source compatibility" {
  local schema="shared/findings/references/breakdown-ready-findings.md"
  local source
  for source in \
    "skills/code:outside-view/SKILL.md" \
    "skills/code:refactor-opportunities/SKILL.md" \
    "skills/code:agent-readiness/SKILL.md"; do
    grep -qF 'none (not a git repository)' "$source"
  done
  grep -qF 'dirty (<N> paths)' "$schema"
  assert_concepts "$schema" "Consumer Contract" "do not combine sources|never combine sources" "\`dirty (<N> paths)\`"
  grep -qF 'if any source says `dirty (<N> paths)`' "shared/findings/references/findings-intake.md"
}

@test "breakdown intakes preserve schema suggestion severity" {
  local source="shared/findings/references/findings-intake.md"
  grep -qF 'severity (`critical`, `high`, `medium`, `low`, or `suggestion`)' "$source"
}

@test "shared resumable fan-out contract defines identity, persistence, re-entry, and cleanup" {
  local contract="shared/agents/references/resumable-fanout.md"
  local phrase
  for phrase in 'git check-ignore -q -- .context/<skill-slug>/' 'scripts/worktree-tree-id.sh' \
    'git hash-object --stdin' 'Write `manifest.json` before launching any agent' \
    '<!-- fanout-result: <id> complete -->' 'reuse its roster exactly' 'within the last 24 hours' \
    'A complete run is never resumed.' 'Never use `rm -rf`.' \
    '`Agents launched: N` counts only agents launched by this invocation.' 'Agents reused: <M> (run <run-id>)'; do
    grep -qF -- "$phrase" "$contract"
  done
}

@test "resumable fan-out cleanup preserves and names recent running runs regardless of key" {
  local contract="shared/agents/references/resumable-fanout.md"
  assert_concepts "$contract" "Re-Entry" "newest run directory" "same key" "\`status\` \`running\`" "within the last 24 hours|in the last 24 hours"
  assert_concepts "$contract" "Stale Runs" "stale when|stale if" "older than 24 hours" "unreadable" "\`schema\` is unknown" "never resume|do not resume"
  assert_concepts "$contract" "Stale Runs" "before creating a new run directory" "\`complete\` or stale" "\`trash\`" "never use \`rm -rf\`|do not use \`rm -rf\`"
  assert_concepts "$contract" "Stale Runs" "leave every other \`running\` run" "known \`schema\`" "last 24 hours" "regardless of its key" "\`Live runs skipped: <run-id>, ...\`"
}

@test "audit fan-outs adopt the resumable contract and register their run directories" {
  local contract_path='${CLAUDE_PLUGIN_ROOT}/shared/agents/references/resumable-fanout.md'
  local tree_path='${CLAUDE_PLUGIN_ROOT}/scripts/worktree-tree-id.sh'
  local skill
  for skill in code:refactor-opportunities code:agent-readiness code:outside-view; do
    grep -qF "$contract_path" "skills/$skill/SKILL.md"
    grep -qF "$tree_path" "skills/$skill/SKILL.md"
  done
  assert_concepts "skills/code:refactor-opportunities/references/ranked-mode.md" "Execution Setup" "research reviewers" "stage 1" "challenge reviewer is stage 2"
  assert_concepts "skills/code:outside-view/SKILL.md" "Elicit" "stage 1" "never relaunch a rater|do not relaunch a rater" "has a result" "never receive the run directory path|do not receive the run directory path"
  grep -qF 'the resolved `OUTPUT_PATH`' "skills/code:outside-view/SKILL.md"
  grep -qF 'the execution mode (`team` or `solo`)' "skills/code:refactor-opportunities/SKILL.md"
  grep -qF -- '--exclude AGENT_NATIVE_AUDIT.md' "skills/code:agent-readiness/SKILL.md"
  grep -qF -- '--exclude "$OUTPUT_PATH"' "skills/code:outside-view/SKILL.md"
  grep -qF -- '--exclude <each report output path this skill can write>' "skills/code:refactor-opportunities/SKILL.md"
  grep -qF 'End the run with `Agents launched: N`' "skills/code:refactor-opportunities/SKILL.md"
  run python3 - "shared/workflow-artifacts/references/workflow-artifacts.json" << 'PY'
import json
import pathlib
import sys

entries = {
    entry["path"]: entry["cleanup"]
    for entry in json.loads(pathlib.Path(sys.argv[1]).read_text())["artifacts"]
    if "cleanup" in entry
}
wanted = (".context/code-refactor-opportunities/", ".context/code-agent-readiness/", ".context/code-outside-view/")
missing = [
    path
    for path in wanted
    if entries.get(path, {}).get("type") != "dir" or entries[path].get("retention") != "disposable"
]
raise SystemExit("unregistered run directories: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "audit fan-outs select subagent models through the shared policy before work" {
  run python3 - "$PWD" << 'PY'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
policy = "${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/model-selection.md"
first_step = {
    "code:refactor-opportunities": "## Workflow",
    "code:agent-readiness": "## Step 1: Detect Codebase Context",
    "code:outside-view": "### 1. Minimal Orient",
}
errors = []
for skill, step in first_step.items():
    text = (root / f"skills/{skill}/SKILL.md").read_text()
    hint = next(line for line in text.splitlines() if line.startswith("argument-hint:"))
    if "[--subagent-model <model>]" not in hint:
        errors.append(f"{skill}: argument hint lacks the model flag")
    if policy not in text or "## Non-Review Subagent Roles" not in text:
        errors.append(f"{skill}: does not load the non-review model policy")
    elif text.index(policy) > text.index(step):
        errors.append(f"{skill}: model policy is read after work starts")
    if "`subagent_model` key slot" not in text:
        errors.append(f"{skill}: selection is not recorded in the resume key")
raise SystemExit("\n".join(errors) if errors else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
  assert_concepts "skills/code:refactor-opportunities/references/ranked-mode.md" "Execution Setup" "every research reviewer" "challenge reviewer" "model selected under **Subagent models**"
  assert_concepts "skills/code:outside-view/SKILL.md" "^Workflow" "cross-model rater" "keeps its own provider and isolation policy" "never selects, replaces, or lowers it|does not select, replace, or lower it"
}

@test "refactor opportunities leads with ordered fixes covering grouped and standalone findings" {
  local template="skills/code:refactor-opportunities/assets/report-template.md"
  local example="skills/code:refactor-opportunities/references/synthesis-example.md"
  local guide="docs/usage/code-refactor-opportunities.md"
  run python3 - "$template" << 'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text()
headings = [line for line in text.splitlines() if line.startswith('## ')]
assert headings[headings.index('## Executive Summary') + 1] == '## Fixes'
assert headings.count('## Fixes') == 1
assert '## Patterns & Themes' not in headings
assert '## Recommended Refactor Order' not in headings
assert headings.index('## Fixes') < headings.index('## High Severity')
PY
  [ "$status" -eq 0 ]
  grep -qF '### FIX-1: {{Fix to make}}' "$template"
  grep -qF '### FIX-2: Inline the label forwarding function' "$example"
  grep -qF '**Findings removed:**' "$template"
  grep -qF '**Edit size (lines):**' "$template"
  grep -qF '**Automation candidate:**' "$template"
  grep -qF 'Fixes and the severity tables' "$template"
  assert_concepts "$template" "^Fixes" "nothing is worth changing" "None." "special-case counts" "outside PR scope"
  grep -qF 'Read `references/synthesis-example.md` before grouping findings' "$REFACTOR_SKILL"
  assert_concepts "$REFACTOR_SKILL" "Phase 3" "named by their fix" "exactly one fix entry" "every ungrouped finding|each ungrouped finding" "its own entry"
  grep -qF 'Top 3 fixes in recommended order' "$REFACTOR_SKILL"
  grep -qF '## Problems collected' "$example"
  grep -qF '## Fixes in recommended order' "$example"
  grep -qF 'After the Executive Summary, one Fixes section' "$guide"
}

@test "small refactor scans scale launches and decision reads without narrowing evidence" {
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "KNOWN_ADRS" "unindexed titles and statuses" "only \`ACCEPTED\`" "search across the records" "rejected alternatives" "not just filenames"
  assert_required_text "$REFACTOR_SKILL" 'Before keeping or dropping a finding'
  assert_concepts "$REFACTOR_SKILL" "Phase 1" "one inline pass" "separate modules" "explicit parallel requests" "parallel roster" "no fan-out directory" "launch zero agents|launches zero agents"
  assert_required_text "$REFACTOR_SKILL" 'special-case and state inventories'
}
