#!/usr/bin/env bats
# Contracts of the repository's own registry and the skills it names.

load 'test_helper/common'
load 'test_helper/lint-skill-contracts'

siw_spec_exclusion_expected_paths() {
  printf '%s\n' \
    "trackbed/skills/discovery:interview/references/siw-mode.md" \
    "trackbed/skills/siw:generate-phases/SKILL.md" \
    "trackbed/skills/siw:init/SKILL.md" \
    "trackbed/skills/siw:spec-audit/SKILL.md" \
    "trackbed/skills/siw:spec-audit/references/spec-resolution.md" \
    "trackbed/skills/siw:transfer-to-linear/references/artifact-extraction.md" \
    "trackbed/skills/workflow:cleanup-artifacts/references/siw-mode.md"
}

@test "real synced contract registry passes current tree" {
  run python3 "$SCRIPT"

  [ "$status" -eq 0 ]
  [[ "$output" == *"skill contract lint passed."* ]] || false
}

@test "review diff collection uses one synchronized NUL consumer contract" {
  run python3 - \
    "$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml" \
    "$BATS_TEST_DIRNAME/../.." << 'PY'
import json
import pathlib
import re
import shlex
import sys

registry_path, repo_root = map(pathlib.Path, sys.argv[1:])
registry = json.loads(registry_path.read_text())
contracts = {
    entry["name"]: entry
    for entry in registry["text_contracts"]
}
contract_name = "pr-review-collect-review-diff-nul-block"
# Review producers opt into stack context; the other consumers read an empty field.
expected_args = {
    "trackbed/skills/pr:code-review/SKILL.md": ["--strict", "--stack-context"],
    "trackbed/skills/pr:product-review/SKILL.md": ["--strict", "--stack-context"],
    "trackbed/skills/code:copy-review/SKILL.md": ["--strict"],
    "trackbed/skills/pr:convention-review/SKILL.md": ["--strict", "--stack-context"],
    "trackbed/skills/pr:overengineering-review/SKILL.md": [
        "--strict",
        "--stack-context",
        "--exclude-review-artifacts",
        "--require-local-artifact",
        "OVERENGINEERING_REVIEW_OVERVIEW.md",
    ],
    "trackbed/skills/pr:gut-check/SKILL.md": [
        "--strict",
        "--exclude-review-artifacts",
        "--stack-context",
    ],
    "trackbed/skills/pr:hindsight/SKILL.md": [
        "--strict",
        "--exclude-review-artifacts",
        "--stack-context",
    ],
    "trackbed/skills/pr:triage-risk/SKILL.md": ["--strict", "--stack-context"],
    "trackbed/skills/debug:find-sibling-bugs/SKILL.md": ["--strict", "--exclude-review-artifacts"],
    "trackbed/skills/qa/references/diff-scope.md": ["--strict"],
    "trackbed/skills/test:audit/SKILL.md": ["--strict"],
    "trackbed/skills/test:refactor/SKILL.md": ["--strict"],
    "trackbed/skills/code:breakdown-findings/references/split-mode.md": ["--tolerate-fetch-failure"],
}
expected_paths = list(expected_args)

def extract(name, relative):
    text = (repo_root / relative).read_text().replace("`", "")
    match = re.search(contracts[name]["extract_regex"], text, flags=re.MULTILINE)
    if match is None:
        raise SystemExit(f"{name} does not match {relative}")
    value = match.group(1) if match.lastindex else match.group(0)
    return "\n".join(line.strip() for line in value.strip().splitlines())


contract = contracts.get(contract_name)
if contract is None:
    raise SystemExit(f"missing review-diff consumer contract: {contract_name}")
if "pr-review-collect-review-diff-json-block" in contracts:
    raise SystemExit("legacy review-diff JSON contract still exists")
if contract["paths"] != expected_paths:
    raise SystemExit(f"{contract_name} paths do not match the final consumer inventory")
if contract.get("inventory") != {
    "glob": "trackbed/skills/**/*.md",
    "marker": 'collect_review_scope "${COLLECT_ARGS[@]}"',
}:
    raise SystemExit(f"{contract_name} must inventory scope calls in skills and their references")
if len({extract(contract_name, relative) for relative in expected_paths}) != 1:
    raise SystemExit(f"{contract_name} contains divergent consumer blocks")

scope_call = extract(contract_name, expected_paths[0])
if 'source "${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" || exit 1' not in scope_call:
    raise SystemExit("consumer must source the installed scope helper")
if 'collect_review_scope "${COLLECT_ARGS[@]}" || exit 1' not in scope_call:
    raise SystemExit("consumer must pass its safety options and stop on failure")

code_review_contract = next(
    item
    for item in registry["required_file_contracts"]
    if item["name"] == "pr-code-review-invocation-shape"
)
if "COLLECT_ARGS=(--strict --stack-context)" not in code_review_contract["contains"]:
    raise SystemExit("code-review required-text contract must preserve strict and stack-context options")

for consumer_path in expected_paths:
    consumer_text = (repo_root / consumer_path).read_text().replace("`", "")
    override = (
        "BASE_REF_ARG"
        if consumer_path in ("trackbed/skills/test:audit/SKILL.md", "trackbed/skills/test:refactor/SKILL.md")
        else "BASE_BRANCH_OVERRIDE"
    )
    collect_args = re.search(
        r"^[ \t]*COLLECT_ARGS=\((.*?)\)\n"
        rf'(?=[ \t]*\[ -n "\$\{{{override}:-\}}" \] '
        rf'&& COLLECT_ARGS\+=\(--base "\${override}"\)$)',
        consumer_text,
        flags=re.MULTILINE | re.DOTALL,
    )
    actual_args = (
        shlex.split(collect_args.group(1), comments=True, posix=True)
        if collect_args is not None
        else None
    )
    if actual_args != expected_args[consumer_path]:
        raise SystemExit(
            f"consumer collector arguments do not match the safety contract: "
            f"{consumer_path}: {actual_args!r}"
        )
PY

  [ "$status" -eq 0 ]
}

@test "Conductor workspace contract retains independent safety invariants" {
  run python3 - "$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml" << 'PY'
import json
import pathlib
import sys

registry = json.loads(pathlib.Path(sys.argv[1]).read_text())
contract = next(
    entry
    for entry in registry["text_contracts"]
    if entry["name"] == "conductor-workspace-boundary-guidance"
)
contract_regex = contract["extract_regex"]
required_invariants = {
    "branch changes require explicit approval": "stay on the current branch absent explicit approval",
    "isolation uses Conductor instead of raw Git": "use another Conductor workspace—not raw worktrees or throwaway branches—for isolation",
    "workspace lifecycle stays host-neutral": "Never remove, reset, or re-point a Conductor workspace path",
    "workspace archival stays in Conductor": "archive workspaces through Conductor",
    "workspace creation needs the user's approval": "create one through Conductor only after the user approves it in this run",
    "agents archive only workspaces their run created": "archive only one this run created, after the user approves it",
    "host detection never widens authority": "Conductor changes defaults, not permissions or safety gates",
}
missing = [
    name for name, clause in required_invariants.items() if clause not in contract_regex
]
if missing:
    raise SystemExit("missing Conductor workspace safety invariants: " + ", ".join(missing))
PY

  [ "$status" -eq 0 ]
}

@test "copy review rubric is owned by the code skill with automatic PR mode" {
  local registry="$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml"
  local code_skill="$BATS_TEST_DIRNAME/../skills/code:copy-review/SKILL.md"
  local code_rubric="$BATS_TEST_DIRNAME/../skills/code:copy-review/references/copy-review-rubric.md"
  local pr_skill="$BATS_TEST_DIRNAME/../skills/pr:copy-review/SKILL.md"

  test -f "$code_skill"
  test -f "$code_rubric"
  test ! -f "$pr_skill"
  grep -qF 'Canonical owner: `trackbed:code:copy-review`.' "$code_rubric"
  grep -qF 'If `FORCE_PR_MODE=true`, set `SCAN_MODE=false`' "$code_skill"
  grep -qF 'equals `BASE_BRANCH`, set `SCAN_MODE=true`' "$code_skill"
  grep -qF 'differs from `BASE_BRANCH`, set `SCAN_MODE=false`.' "$code_skill"
  grep -qF 'the repo root for `--all` or automatic base-branch audit mode' "$code_skill"
  ! grep -qF '"name": "copy-review-rubric"' "$registry" || false
  ! grep -qF '"name": "copy-review-redundancy-scope"' "$registry" || false
  ! grep -qF '"name": "copy-review-ui-relevant-file-types"' "$registry" || false
}

@test "spec-audit uses one skill-local fix-confidence rubric for audit and apply mode" {
  local skills="$BATS_TEST_DIRNAME/../skills"
  local apply_now="$skills/siw:spec-audit/references/apply-now.md"
  local reference='references/fix-confidence-rubric.md'
  local rubric="$skills/siw:spec-audit/$reference"

  test -f "$rubric"
  [ ! -e "$skills/siw:apply-spec-audit-fixes" ]
  [ ! -e "$BATS_TEST_DIRNAME/../shared/siw/$reference" ]
  assert_required_text "$apply_now" "\`$reference\`"
  assert_required_text "$skills/siw:spec-audit/SKILL.md" "\`$reference\`"
  grep -qF 'Critical findings in Completeness, Scope, or Rationale Documentation dimensions always require decisions; treat the legacy `Value Proposition` label in older reports as Rationale Documentation.' "$apply_now"
  grep -qF 'Severity is Critical AND dimension is Completeness, Scope, or Rationale Documentation (`Value Proposition` in legacy reports)' "$rubric"
}

@test "spec-audit rationale documentation contract reaches downstream consumers" {
  local issue_template="$BATS_TEST_DIRNAME/../skills/siw:resolve-audit/assets/issue-spec.md.template"
  local report_format="$BATS_TEST_DIRNAME/../skills/siw:spec-audit/assets/spec-audit-report-format.md"
  local report_summary="$BATS_TEST_DIRNAME/../skills/siw:spec-audit/assets/spec-audit-summary.md"
  local team_mode="$BATS_TEST_DIRNAME/../skills/siw:spec-audit/references/team-mode.md"

  grep -qF 'actionability/testability/rationale documentation/technical design' "$issue_template"
  ! grep -qF 'actionability/testability/value/technical design' "$issue_template" || false
  grep -qF -- '- **Rationale Documentation or Technical Design gaps** -> message design-auditor' "$team_mode"
  ! grep -qF -- '- **Design flaws or value gaps** -> message design-auditor' "$team_mode" || false
  grep -qF '| Rationale Documentation |' "$report_format"
  ! grep -qF '| Value Proposition |' "$report_format" || false
  grep -qF 'Rationale Documentation:' "$report_summary"
  ! grep -qF 'Value Proposition:' "$report_summary" || false
  grep -qxF '**Dimension:** {dimension}' "$report_format"
  grep -qxF '**Severity:** Critical' "$report_format"
  grep -qxF '**Fix Confidence:** {score}/100 ({MECHANICAL|HIGH_CONFIDENCE|MODERATE_CONFIDENCE|REQUIRES_DECISION})' "$report_format"
  grep -qxF '**Location:** {source_file} > {source_section}' "$report_format"
}

@test "siw transfer-to-linear gates duplicate issue content before creation" {
  local skill_text
  local mapping_text
  local extraction_text
  local docs_text

  skill_text="$(cat "$BATS_TEST_DIRNAME/../skills/siw:transfer-to-linear/SKILL.md")"
  mapping_text="$(cat "$BATS_TEST_DIRNAME/../skills/siw:transfer-to-linear/references/linear-mapping.md")"
  extraction_text="$(cat "$BATS_TEST_DIRNAME/../skills/siw:transfer-to-linear/references/artifact-extraction.md")"
  docs_text="$(cat "$BATS_TEST_DIRNAME/../docs/siw.md")"

  [[ "$skill_text" == *'Duplicate-content preflight per `references/linear-mapping.md`'* ]] || false
  [[ "$skill_text" == *'Cross-reference rewrite plan per `references/linear-mapping.md`'* ]] || false
  [[ "$skill_text" == *'Run the final duplicate-content preflight immediately before issue creation'* ]] || false
  [[ "$skill_text" == *'If any unresolved duplicate-content group is found, stop before creating any issue'* ]] || false

  [[ "$mapping_text" == *'**Duplicate content preflight**'* ]] || false
  [[ "$mapping_text" == *'do not silently `skip-existing` on content alone'* ]] || false
  [[ "$mapping_text" == *'Before creating Linear issues, run the duplicate-content preflight above against the final rewritten issue descriptions.'* ]] || false
  [[ "$mapping_text" == *'**Issue-to-issue references:**'* ]] || false
  [[ "$mapping_text" == *'DEV-123 (P4-001)'* ]] || false
  [[ "$mapping_text" == *'Do not rewrite IDs embedded in filenames, paths, URLs, markdown link destinations, inline code, fenced code, or source provenance lines'* ]] || false
  [[ "$mapping_text" == *'Do not rewrite the issue'\''s own canonical `- SIW ID: {id}` metadata line'* ]] || false
  [[ "$mapping_text" == *'Before assembling the Linear description, remove the source issue'\''s inline metadata line'* ]] || false
  [[ "$mapping_text" == *'Preserve escaped table pipes (`\|`)'* ]] || false

  [[ "$extraction_text" == *'Raw substantive body content for duplicate-content preflight.'* ]] || false
  [[ "$extraction_text" == *'Reference inventory from the body and metadata'* ]] || false
  [[ "$docs_text" == *'checks for duplicate issue content before creating Linear issues'* ]] || false
}

@test "siw spec exclusion inventory detects marker removal from every runtime copy" {
  local repo_root="$BATS_TEST_DIRNAME/../.."
  local source_registry="$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml"
  local fixture_root="$TMP_ROOT/siw-inventory"
  local fixture_registry="$fixture_root/registry.yaml"
  local expected_paths_file="$fixture_root/expected-paths.txt"
  local path

  mkdir -p "$fixture_root"
  siw_spec_exclusion_expected_paths > "$expected_paths_file"

  python3 - \
    "$source_registry" \
    "$repo_root" \
    "$fixture_root" \
    "$fixture_registry" \
    "$expected_paths_file" << 'PY'
import json
import pathlib
import shutil
import sys

source_registry, repo_root, fixture_root, fixture_registry, expected_paths_file = map(
    pathlib.Path, sys.argv[1:]
)
registry = json.loads(source_registry.read_text())
contract = next(
    item
    for item in registry["text_contracts"]
    if item["name"] == "siw-spec-exclusion-list"
)
expected_paths = expected_paths_file.read_text().splitlines()
if contract["paths"] != expected_paths:
    raise SystemExit("siw spec exclusion registry does not match the independent test inventory")
for relative in expected_paths:
    destination = fixture_root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(repo_root / relative, destination)
(fixture_root / "registry.yaml").write_text(
    json.dumps(
        {
            "text_contracts": [contract],
            "mechanical": {"max_skill_lines": 10000},
        }
    )
)
PY

  while IFS= read -r path; do
    python3 - "$source_registry" "$repo_root/$path" "$fixture_root/$path" << 'PY'
import json
import pathlib
import sys

registry_path, source_path, fixture_path = map(pathlib.Path, sys.argv[1:])
contract = next(
    item
    for item in json.loads(registry_path.read_text())["text_contracts"]
    if item["name"] == "siw-spec-exclusion-list"
)
marker = contract["inventory"]["marker"]
text = source_path.read_text()
if text.count(marker) != 1:
    raise SystemExit(f"expected one canonical marker in {source_path}")
fixture_path.write_text(text.replace(marker, "Unsynchronized SIW spec-exclusion contract:", 1))
PY

    run python3 "$SCRIPT" --repo-root "$fixture_root" --registry "$fixture_registry"

    [ "$status" -eq 1 ]
    [[ "$output" == *"$path"* ]] || false
    cp "$repo_root/$path" "$fixture_root/$path"
  done < "$expected_paths_file"
}

@test "siw issue creation keeps one reservation protocol after the single-issue skill removal" {
  local generate_phases_text publication_recovery_text publication_text tracker_schema_text triage_text
  generate_phases_text="$(cat "$BATS_TEST_DIRNAME/../skills/siw:generate-phases/SKILL.md")"
  publication_recovery_text="$(cat "$BATS_TEST_DIRNAME/../skills/siw:generate-phases/references/publication-recovery.md")"
  publication_text="$(cat "$BATS_TEST_DIRNAME/../shared/siw/references/issue-publication.md")"
  tracker_schema_text="$(cat "$BATS_TEST_DIRNAME/../shared/siw/references/tracker-schema.md")"
  triage_text="$(cat "$BATS_TEST_DIRNAME/../skills/debug:triage-to-issue/SKILL.md")"

  [ -x "$RESERVATION_HELPER" ]

  [[ "$generate_phases_text" == *'Before approving replacement, read `references/publication-recovery.md`'* ]] || false
  [[ "$generate_phases_text" == *'Before Phase 6 performs its first mutation, read `references/publication-recovery.md`'* ]] || false

  [ ! -e "$BATS_TEST_DIRNAME/../skills/siw:issue-define" ]
  ! grep -rqF "siw:issue-define" "$BATS_TEST_DIRNAME/../skills" || false

  [[ "$generate_phases_text" == *'plan exactly one General issue'* ]] || false
  [[ "$generate_phases_text" == *'no existing issue already covers'* ]] || false
  [[ "$triage_text" == *'this skill owns its SIW write path'* ]] || false
  [[ "$triage_text" == *'never reuse or overwrite an existing issue number'* ]] || false
  [[ "$triage_text" == *'normalized form'*'existing open issue headings'* ]] || false
  [[ "$triage_text" == *'scripts/siw-issue-reservation.sh'* ]] || false
  [[ "$triage_text" == *'shared/siw/references/issue-publication.md'*'Repeat the duplicate check under the publication lock'* ]] || false

  [[ "$publication_text" == *'new-owner'*'Immediately before the first publication write'*'acquire siw'*'owner-bound baseline manifest'* ]] || false
  [[ "$publication_text" == *'stop without exposing, reusing, or cleaning up its token'* ]] || false
  [[ "$publication_text" == *'Under the lock, re-read'*'release publication before asking'*'reserve siw'* ]] || false
  [[ "$publication_text" == *'publish-receipt siw'*'release siw'*'release-batch siw'*'release-publication siw'* ]] || false
  [[ "$publication_text" == *'every ID whose issue file, overview row, or log entry changed since acquisition'* ]] || false
  [[ "$publication_text" == *'separate normal-path `verify-receipt`'*'unnecessary'* ]] || false
  [[ "$publication_text" == *"A later recovery session may use the retained token only after the user explicitly confirms"* ]] || false
  [[ "$publication_text" == *'Never delete claims based on age or filename'*"never clean up a different owner's token"* ]] || false

  [[ "$publication_recovery_text" == *'Build the complete provisional-to-final map'* ]] || false
  [[ "$publication_recovery_text" == *'reserve-batch siw <prefix> <owner-token> 100 <provisional-id>...'* ]] || false
  [[ "$publication_recovery_text" == *'retries collisions with exclusive atomic claims'* ]] || false
  [[ "$publication_recovery_text" == *'update filenames, headings, dependencies, related IDs, overview rows, and log ranges before writing'* ]] || false
  [[ "$publication_recovery_text" == *'REPLACE_APPROVED_SNAPSHOT'*'git hash-object'* ]] || false
  [[ "$publication_recovery_text" == *'compare it with `REPLACE_APPROVED_SNAPSHOT`, regardless of `git status`'* ]] || false
  [[ "$publication_recovery_text" == *'replacement issue path must be a non-symlink regular file'* ]] || false
  [[ "$publication_recovery_text" == *'path_hash="$(git hash-object "$path")" || exit 1'* ]] || false
  [[ "$publication_recovery_text" == *'separate sort defined in the `Replacement approval snapshot` section above'* ]] || false
  [[ "$publication_recovery_text" == *'release-publication siw <owner-token>'*'because no replacement IDs have been reserved yet'* ]] || false
  [[ "$publication_recovery_text" == *'reacquire with the retained token'*'recompute the snapshot'* ]] || false
  [[ "$publication_recovery_text" == *'REMOVED_ISSUE_IDS'* ]] || false
  [[ "$publication_recovery_text" == *'append every `REMOVED_ISSUE_IDS` value after the final IDs'* ]] || false
  [[ "$publication_recovery_text" == *'Release only the completed final-ID reservations'* ]] || false
  [[ "$publication_recovery_text" == *'failed multi-ID reservation attempt must unwind every exact reservation created by that attempt'* ]] || false
  [[ "$publication_recovery_text" == *'Once replacement deletion starts, never abandon any replacement reservation'* ]] || false
  [[ "$publication_recovery_text" == *'verify-receipt siw <owner-token>'*'legacy-only zero-ID recovery receipt'* ]] || false
  [[ "$publication_recovery_text" == *'legacy lock with an owned reservation'*'reject'* ]] || false
  [[ "$generate_phases_text" == *'Read `${CLAUDE_PLUGIN_ROOT}/shared/siw/references/tracker-schema.md`'* ]] || false
  [[ "$tracker_schema_text" == *'Phase 6.2'* ]] || false
  [[ "$tracker_schema_text" != *'ask the user whether'* ]] || false
}

@test "siw single-issue creators use the shared overview update procedure" {
  local skills="$BATS_TEST_DIRNAME/../skills"
  local schema="$BATS_TEST_DIRNAME/../shared/siw/references/tracker-schema.md"
  local schema_path='${CLAUDE_PLUGIN_ROOT}/shared/siw/references/tracker-schema.md'
  local creator schema_text
  local spec_audit="$skills/siw:spec-audit/SKILL.md"
  local handoff="When \`ISSUE_CREATION_AVAILABLE=true\`, supply \`$schema_path\` to \`references/issue-creation.md\` for the overview update."

  for creator in qa:intake siw:resolve-audit debug:triage-to-issue; do
    grep -Fq "follow **Single-Issue Updates** in \`$schema_path\`" "$skills/$creator/SKILL.md"
  done
  assert_text_order "$spec_audit" "$handoff" 'If `AUTO_MODE=true`, follow `references/issue-creation.md`'
  assert_text_order "$spec_audit" "$handoff" 'If the user chooses **Create SIW issues**, read and follow `references/issue-creation.md`'
  grep -Fq 'follow **Single-Issue Updates** in the shared `tracker-schema.md`' \
    "$skills/siw:spec-audit/references/issue-creation.md"

  schema_text="$(cat "$schema")"
  [[ "$schema_text" == *'**7-column**'*'keep that schema and emit Mode'* ]] || false
  [[ "$schema_text" == *'**6-column**'*'preserve it for compatibility'* ]] || false
  [[ "$schema_text" == *'**5-column**'*'preserve that schema and do not inject Size or Mode'* ]] || false
  [[ "$schema_text" == *'## Phase Generation'*'preserve any existing summary exactly as written'* ]] || false
  [[ "$schema_text" == *'## Single-Issue Updates'*'empty `_None_` row, replace it'* ]] || false
  [[ "$schema_text" == *'from all real issue files for that section'*'Mixed — see issue files for exact guidance'* ]] || false
  [[ "$schema_text" == *'Keep the summary absent in existing legacy sections that lack it'* ]] || false
  [[ "$schema_text" == *'If the overview write fails'*'Report which of the issue file, overview, and log were written'* ]] || false
}

@test "siw issue creators finish shared publication after writing the log" {
  local skills="$BATS_TEST_DIRNAME/../skills"

  assert_text_order "$skills/debug:triage-to-issue/SKILL.md" \
    'Add the created ID, date, and title or ID-free summary' \
    'Complete the shared verification, receipt, and release steps before post-create verification.'
  assert_text_order "$skills/qa:intake/SKILL.md" \
    'Log entry: update `siw/LOG.md` Current Progress' \
    'Complete shared verification, receipt, and release before reporting the SIW ticket as filed or starting the next child.'
  assert_text_order "$skills/siw:generate-phases/SKILL.md" \
    '### 6.3 Update siw/LOG.md' \
    'Complete shared verification, receipt, and release using the phase-specific rules'
  assert_text_order "$skills/siw:resolve-audit/SKILL.md" \
    'Append a one-line entry to `siw/LOG.md`' \
    'Complete the shared verification, receipt, and release.'
  assert_text_order "$skills/siw:spec-audit/references/issue-creation.md" \
    'Follow the shared `issue-publication.md` procedure' 'Reserve a `G` ID'
  assert_text_order "$skills/siw:spec-audit/references/issue-creation.md" \
    'Reserve a `G` ID' 'Create issue file `siw/issues/ISSUE-G-'
  assert_text_order "$skills/siw:spec-audit/references/issue-creation.md" \
    'Append `- Spec quality audit: created G-{NNN} for {finding-id}`' \
    'Complete the shared verification, receipt, and release before processing the next finding.'
}

@test "migrated guidance contracts stay registered" {
  assert_required_contracts_registered \
    pr-create-gh-prevalidation \
    pr-create-description-generation-contract \
    pr-create-linear-id-normalization \
    pr-create-branch-linear-state \
    pr-create-body-file-contract \
    pr-create-edit-loop-linear-normalization \
    pr-create-state-restoration-contract \
    pr-generate-description-subskill-contract \
    pr-generate-description-main-guidance \
    pr-generate-description-template-discovery \
    pr-generate-description-template-and-test-plan-rules \
    pr-generate-description-section-template-rules \
    pr-generate-description-output-cleanliness \
    pr-generate-description-antipattern-examples \
    pr-generate-description-cold-read-gate \
    pr-generate-description-direct-update-safety \
    pr-generate-description-save-and-checklist-contract \
    pr-generate-description-direct-update-checklist \
    pr-plan-reconcile-safety \
    pr-plan-reconcile-migration-guidance \
    pr-plan-split-reconcile-scope \
    linear-issue-implement-reference-mapping \
    linear-issue-implement-display-template \
    linear-issue-implement-plan-template \
    linear-issue-implement-public-note \
    workflow-artifact-cleanup-names
}

@test "reconcile workflow stays in the base diff scope" {
  run python3 - "$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml" << 'PY'
import json
import pathlib
import sys

registry = json.loads(pathlib.Path(sys.argv[1]).read_text())
reconcile_path = (
    "trackbed/skills/code:breakdown-findings/"
    "references/reconcile-workflow.md"
)
base_diff_paths = set(registry.get("base_diff_scope", {}).get("paths", []))
if reconcile_path not in base_diff_paths:
    raise SystemExit("reconcile workflow is missing from base_diff_scope paths")
PY

  [ "$status" -eq 0 ]
}

@test "shared contract-registry assertion reports unregistered contract names" {
  run assert_required_contracts_registered \
    workflow-artifact-cleanup-names \
    definitely-not-a-registered-contract

  [ "$status" -ne 0 ]
  [[ "$output" == *"missing required_file_contracts: definitely-not-a-registered-contract"* ]] || false
}
