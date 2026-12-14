#!/usr/bin/env bats
#
# Guidance contracts for the codebase audit family. The skills are LLM-driven
# prose, so these tests pin the cost, safety, and report contracts as text.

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
	grep -qF "Honor \`--ranked\` only when the user's own message typed \`--ranked\`" "$REFACTOR_SKILL"
	grep -qF 'must never add `--ranked`' "$REFACTOR_SKILL"
	grep -qF 'stop before launching any agent' "$REFACTOR_SKILL"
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
	grep -qF 'Default is `20`; cap at `30` unless the user explicitly asks for a broader inventory.' "$AUDIT_WORKFLOW"
	grep -qF 'For the full nine-reviewer set, the quorum is at least seven successful research reviewers.' "$AUDIT_WORKFLOW"
	grep -qF 'Ranked mode audits full, path, or feature scopes.' "$RANKED_MODE"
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
	grep -qF 'Run this section only when `AUDIT_MODE=solo`; launch no reviewers.' "$AUDIT_WORKFLOW"
}

@test "ADR filters keep a finding whose ADR the code has drifted from" {
	grep -qF 'An ADR the code no longer follows cannot settle a finding: before dropping one, check that the code the ADR governs still does what it decided.' "$REFACTOR_SKILL"
	grep -qF '`_"code has drifted from ADR-NNNN at <file:line> — the record or the code is wrong"_`' "$REFACTOR_SKILL"
	grep -qF 'keep a finding whose ADR the code has drifted from, with the drift named' "$RANKED_MODE"
	grep -qF 'or the code no longer follows the ADR, and name that drift with the finding' "$AUDIT_WORKFLOW"
	grep -qF 'An accepted ADR explains an issue only while the code still follows it' "$AUDIT_WORKFLOW"
	grep -qF 'id: shadcn-improve-audit-playbook' "skills/code:refactor-opportunities/references/sources.yaml"
}

@test "ranked mode preserves the explicit history baseline" {
	grep -qF '[--ranked [--solo] [--output <path>] [--max-findings N] [--base <ref>]]' <(sed -n '/^argument-hint:/p' "$REFACTOR_SKILL")
	grep -qF 'resolve an explicit `--base <ref>` with `git rev-parse' "$REFACTOR_SKILL"
	grep -qF 'store it as `HISTORY_BASE_REF`' "$REFACTOR_SKILL"
	grep -qF '"${HISTORY_BASE_REF:-HEAD}"' "$REFACTOR_SKILL"
	grep -qF "Use Phase 1's \`HISTORY_BASE_REF\` for churn, co-change, and other history signals" "$RANKED_MODE"
	grep -qF 'never changes the ranked file scope' "$RANKED_MODE"
}

@test "refactor opportunities prepares a scan for a planned change with --for" {
	grep -qF '[--for <spec-file | description>]' <(sed -n '/^argument-hint:/p' "$REFACTOR_SKILL")
	grep -qF 'Remove `--for <value>` from `$ARGUMENTS` first so its value never feeds the scope rules.' "$REFACTOR_SKILL"
	grep -qF '`--for prepares a full, path, or feature scan for a planned change; drop pr or --ranked, or drop --for.`' "$REFACTOR_SKILL"
	grep -qF 'Only a single path-shaped token with no spaces that does not resolve triggers a clarification ask' "$REFACTOR_SKILL"
	grep -qF 'prioritize the `CHANGE_TARGETS` inside the scan scope in `HOT_SPOTS`, keeping their commit counts' "$REFACTOR_SKILL"
	grep -qF 'With `--for`, list pairs that include a `CHANGE_TARGETS` file first' "$REFACTOR_SKILL"
	grep -qF 'the `PLANNED_CHANGE` text with `--for`' "$REFACTOR_SKILL"
	grep -qF 'Why skipping: does not ease the planned change' "$REFACTOR_SKILL"
	grep -qF 'report that the planned change needs no preparatory refactor' "$REFACTOR_SKILL"
	grep -qF 'Full, path, and feature runs without `--for` skip this step.' "$REFACTOR_SKILL"
	grep -qF '**With `PLANNED_CHANGE` set, apply the change relevance gate.**' "$REFACTOR_SKILL"
	grep -qF -- '- **Change relevance** — only when the caller set `PLANNED_CHANGE`' "skills/code:refactor-opportunities/references/checklist.md"
	grep -qF 'add a `Change Relevance` column in the same position instead' "skills/code:refactor-opportunities/assets/report-template.md"
}

@test "refactor opportunities defines the Rule of 500 once and lets every scope find nothing worth changing" {
	local template="skills/code:refactor-opportunities/assets/report-template.md"
	grep -qF "A theme's **edit size** is the number of lines its coordinated fix would edit, call sites included" "$REFACTOR_SKILL"
	grep -qF '9. **Rule of 500 — automation trigger.**' "$REFACTOR_SKILL"
	grep -qF 'For any theme whose edit size is over **500 lines**, mark the theme as an automation candidate' "$REFACTOR_SKILL"
	grep -qF 'Flags themes whose fix edits over 500 lines as automation candidates.' "$REFACTOR_SKILL"
	grep -qF 'its edit size as defined by the Phase 3 Rule of 500' "$template"
	[ "$(cat "$REFACTOR_SKILL" "$template" | grep -c 'edit size\*\* is')" -eq 1 ]
	run grep -niE '≥ ?500|500 or more|exceeds \**500|combined (line count|lines|blast radius)' "$REFACTOR_SKILL" "$template"
	[ "$status" -eq 1 ] || { echo "$output"; false; }

	grep -qF '6. **Decide whether anything is worth changing.** In every scope, the outcome is _nothing worth changing_ when no finding or deepening candidate survives steps 3-5, or every surviving finding has LOW confidence and no deepening candidate survives.' "$REFACTOR_SKILL"
	grep -qF 'Why skipping: low confidence' "$REFACTOR_SKILL"
	grep -qF 'When Phase 3 step 6 found nothing worth changing' "$REFACTOR_SKILL"
	grep -qF '{{Nothing worth changing, in every scope: when no finding or deepening candidate survived Phase 3 steps 3-5, or every surviving finding had LOW confidence and no deepening candidate survived' "$template"

	grep -qF 'After a full, path, or feature run without `--for`, end the summary with one line:' "$REFACTOR_SKILL"
	grep -qF 'rerun with --for <spec-file | description>.' "$REFACTOR_SKILL"
	grep -qF '"what would make this hard-to-test module ready for its first tests?"' "$REFACTOR_SKILL"
	grep -qF 'Phase 3 step 9' "skills/code:refactor-opportunities/references/sources.yaml"
}

@test "refactor opportunities hands off one chosen item and never blocks a calling skill" {
	grep -qF '10. **Hand off one item.** Unless another skill invoked this one' "$REFACTOR_SKILL"
	grep -qF 'Do not design or implement it in this run.' "$REFACTOR_SKILL"
	grep -qF "pass the next step only that item's report blocks and the report's \`## Report Provenance\` section, not the whole report" "$REFACTOR_SKILL"
	grep -qF '`trackbed:discovery:interview --decision-tree`' "$REFACTOR_SKILL"
	grep -qF '`trackbed:code:api-design --design-twice`' "$REFACTOR_SKILL"
	grep -qF '`/trackbed:linear:breakdown-findings`' "$REFACTOR_SKILL"
	grep -qF "passing the report's \`## Report Provenance\` section followed by that item's \`## Breakdown-Ready Finding Data\` block as the source" "$REFACTOR_SKILL"
	grep -qF 'To schedule every remaining item instead' "$REFACTOR_SKILL"
	grep -qF '9. **Close the rejection loop.**' "$REFACTOR_SKILL"
	grep -qF 'then Phase 4 step 10 with `WA-NNN` IDs to hand off one item' "$RANKED_MODE"
}

@test "refactor opportunities traces implicit state machines through one skill-local method" {
	local method="skills/code:refactor-opportunities/references/implicit-state-machines.md"
	local checklist="skills/code:refactor-opportunities/references/checklist.md"
	local template="skills/code:refactor-opportunities/assets/report-template.md"
	local shape
	[ -f "$method" ]
	grep -qF 'An implicit state machine is a value, or a combination of values, that:' "$method"
	for shape in 'A terminal state can be left.' 'A queued state has no exit.' \
		"Delayed work doesn't re-check its assumptions." 'An owner exists but writers bypass it.' \
		"Fields that belong to a state don't move with it." 'Two machines on one record have no shared rule.' \
		'A copy is kept in sync by hand.' 'One condition is restated in many places, with differences.' \
		'Check-then-act races and repeated actions.' 'Client flows disagree, or reset at the wrong time.' \
		'Old records are missing the field.'; do
		grep -qF "**$shape**" "$method"
	done
	[ "$(sed -n '/^## Risk Shapes$/,/^## /p' "$method" | grep -cE '^[0-9]+\. \*\*')" -eq 11 ]
	grep -qF 'A candidate that no shape applies to is not a finding.' "$method"
	grep -qF "The exception is a candidate with no owner that the caller's planned change adds a writer or state to" "$method"
	grep -qF "Do not introduce a state-machine library the repository doesn't already use." "$method"

	grep -qxF '## 11. Implicit State Machines' "$checklist"
	grep -qF '`references/implicit-state-machines.md`' "$checklist"
	grep -qF '**In PR scope,** check only whether the PR does one of these, and record it under the risk shape in parentheses:' "$checklist"

	grep -qF 'refactoring candidates and implicit state machines.' <(sed -n '/^description:/p' "$REFACTOR_SKILL")
	grep -qF -- '- **Agent 5 — State & Lifecycle**: category 11 (Implicit State Machines) in full, path, and feature scopes' "$REFACTOR_SKILL"
	grep -qF 'Pass it the resolved path of `references/implicit-state-machines.md`' "$REFACTOR_SKILL"
	grep -qF "each slice traces its machines' writers across the whole scope" "$REFACTOR_SKILL"
	grep -qF 'With `--for`, it starts with the state the planned change adds to or writes.' "$REFACTOR_SKILL"
	grep -qF 'In PR scope, skip Agent 5 and pass Agent 2 the same method path' "$REFACTOR_SKILL"
	grep -qF 'so the refactor gate in review convergence launches no extra agent' "$REFACTOR_SKILL"
	grep -qF "Category 11's PR checks are the exception" "$REFACTOR_SKILL"
	sed -n '/^### Phase 3/,/^### Phase 4/p' "$REFACTOR_SKILL" |
		grep -qF 'Keep category 11 PR-check findings active even when their fix updates an owner or readers the PR left unchanged'
	grep -qF "go in the report's State Machines section as well as the severity tables" "$REFACTOR_SKILL"
	grep -qF 'a category 11 machine counts as one location, however many writers it lists' "$REFACTOR_SKILL"
	grep -qF 'For a category 11 item, add its State Machines block after that block' "$REFACTOR_SKILL"
	grep -qF -- '- `references/implicit-state-machines.md` — the method the Correctness & invariants reviewer uses for state transitions.' "$REFACTOR_SKILL"
	local reread decide
	reread=$(grep -nF 'Re-read the writer and guard behind each category 11 finding rated high' "$REFACTOR_SKILL" | cut -d: -f1)
	decide=$(grep -nF '6. **Decide whether anything is worth changing.**' "$REFACTOR_SKILL" | cut -d: -f1)
	[ -n "$reread" ] && [ -n "$decide" ] && [ "$reread" -lt "$decide" ]

	grep -qxF '## State Machines' "$template"
	grep -qF 'Inventory: N candidates found, M traced, K with a risk.' "$template"
	grep -qF 'to the Correctness & invariants reviewer as its method for state transitions' "$RANKED_MODE"
	grep -qF "put a machine's writers and owner in its evidence" "$RANKED_MODE"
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
	run python3 - "shared/workflow-artifacts/references/workflow-artifacts.json" <<'PY'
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
	[ "$status" -eq 0 ] || { echo "$output"; false; }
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
	grep -qF 'Do not combine sources when any provenance says `dirty (<N> paths)`' "$schema"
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
	assert_required_text "$contract" 'whose manifest has the same key, `status` `running`, and `created_at` within the last 24 hours'
	assert_required_text "$contract" 'A run is stale when it is older than 24 hours, its manifest is unreadable, or its `schema` is unknown.'
	assert_required_text "$contract" 'Before creating a new run directory, move every `complete` or stale run directory of this skill to the Trash with `trash`.'
	assert_required_text "$contract" 'leave every other `running` run with a readable manifest, a known `schema`, and `created_at` within the last 24 hours in place, regardless of its key'
	assert_required_text "$contract" 'If cleanup skipped any such runs, list their IDs in the run summary as `Live runs skipped: <run-id>, ...`.'
}

@test "audit fan-outs adopt the resumable contract and register their run directories" {
	local contract_path='${CLAUDE_PLUGIN_ROOT}/shared/agents/references/resumable-fanout.md'
	local tree_path='${CLAUDE_PLUGIN_ROOT}/scripts/worktree-tree-id.sh'
	local skill
	for skill in code:refactor-opportunities code:agent-readiness code:outside-view; do
		grep -qF "$contract_path" "skills/$skill/SKILL.md"
		grep -qF "$tree_path" "skills/$skill/SKILL.md"
	done
	grep -qF 'the challenge reviewer is stage 2' "skills/code:refactor-opportunities/references/ranked-mode.md"
	grep -qF 'never relaunch a rater that has a result' "skills/code:outside-view/SKILL.md"
	grep -qF 'Raters never receive the run directory path' "skills/code:outside-view/SKILL.md"
	grep -qF 'the resolved `OUTPUT_PATH`' "skills/code:outside-view/SKILL.md"
	grep -qF 'the execution mode (`team` or `solo`)' "skills/code:refactor-opportunities/SKILL.md"
	grep -qF -- '--exclude AGENT_NATIVE_AUDIT.md' "skills/code:agent-readiness/SKILL.md"
	grep -qF -- '--exclude "$OUTPUT_PATH"' "skills/code:outside-view/SKILL.md"
	grep -qF -- '--exclude <each report output path this skill can write>' "skills/code:refactor-opportunities/SKILL.md"
	grep -qF 'End the run with `Agents launched: N`' "skills/code:refactor-opportunities/SKILL.md"
	run python3 - "shared/workflow-artifacts/references/workflow-artifacts.json" <<'PY'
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
	[ "$status" -eq 0 ] || { echo "$output"; false; }
}

@test "audit fan-outs select subagent models through the shared policy before work" {
	run python3 - "$PWD" <<'PY'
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
	[ "$status" -eq 0 ] || { echo "$output"; false; }
	grep -qF 'with the model selected under **Subagent models**' "skills/code:refactor-opportunities/references/ranked-mode.md"
	grep -qF 'keeps its own provider and isolation policy' "skills/code:outside-view/SKILL.md"
}

@test "refactor opportunities leads with ordered fixes covering grouped and standalone findings" {
	local template="skills/code:refactor-opportunities/assets/report-template.md"
	local example="skills/code:refactor-opportunities/references/synthesis-example.md"
	local guide="docs/usage/code-refactor-opportunities.md"
	run python3 - "$template" <<'PY'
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
	grep -qF 'retaining the special-case counts outside PR scope' "$template"
	grep -qF 'Read `references/synthesis-example.md` before grouping findings' "$REFACTOR_SKILL"
	grep -qF 'give every ungrouped finding its own entry' "$REFACTOR_SKILL"
	grep -qF 'Top 3 fixes in recommended order' "$REFACTOR_SKILL"
	grep -qF '## Problems collected' "$example"
	grep -qF '## Fixes in recommended order' "$example"
	grep -qF 'After the Executive Summary, one Fixes section' "$guide"
}

@test "small refactor scans scale launches and decision reads without narrowing evidence" {
    assert_required_text "$REFACTOR_SKILL" 'including unindexed titles and statuses'
    assert_required_text "$REFACTOR_SKILL" 'rejected alternatives, not just filenames'
    assert_required_text "$REFACTOR_SKILL" 'Before keeping or dropping a finding'
    assert_required_text "$REFACTOR_SKILL" 'Inline scans keep no fan-out directory and launch zero agents'
    assert_required_text "$REFACTOR_SKILL" 'special-case and state inventories'
    assert_required_text "$REFACTOR_SKILL" 'separate modules, broader scopes, PR convergence and explicit parallel requests use the parallel roster'
}
