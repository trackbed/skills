#!/usr/bin/env bats

@test "Linear issue to PR freezes intent and delegates shared review convergence" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    preflight="skills/linear:issue-to-pr/references/delegated-skills.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"
    readme="../README.md"
    review_guide="docs/review.md"

    test -f "$parent"
    test -f "$preflight"
    test -f "$convergence"
    test -f "$policy"
    grep -qF "including one transferred from SIW" "$parent"
    grep -qF "untransferred local SIW issues" "$parent"
    ! grep -qF "SIW-tracked issues" "$parent" || false
    grep -qF "trackbed:linear:issue-implement" "$parent"
    grep -qF "## Step 3: Freeze Linear Intent and Invoke Review Convergence" "$parent"
    grep -qF "Compose \`{issue-requirements}\` once" "$parent"
    grep -qF "read \`references/delegated-skills.md\` and complete its installed-skill preflight" "$parent"
    grep -qF "When \`SHIP_MODE=true\`, also confirm the publication children" "$parent"
    grep -qF "Do not tell the user to start a child manually after the delegated transition has already moved the issue" "$preflight"
    grep -qF -- "--archive-key linear-issue-to-pr" "$parent"
    grep -qF -- "--requirements {issue-requirements}" "$parent"
    grep -qF "JSON-decode the returned \`Requirements JSON\` field" "$parent"
    grep -qF "equal \`{issue-requirements}\` byte-for-byte" "$parent"
    grep -qF "name: pr:review-convergence" "$convergence"
    grep -qF "user-invocable: true" "$convergence"
    grep -qF "disable-model-invocation: false" "$convergence"
    grep -qF "The same phase is also used by \`trackbed:code:plan-to-pr\`" "$review_guide"
    ! grep -qF "kramme:linear:issue-review" "$parent" "$convergence" "$readme" "$review_guide" || false
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "issue-to-pr binds model and effort overrides to the phase launches and post-CI review" {
  load 'test_helper/common'
  local skill="$BATS_TEST_DIRNAME/../skills/linear:issue-to-pr"
  local delegated="$skill/references/delegated-skills.md"
  assert_required_text "$skill/SKILL.md" 'with the implementation model and effort resolved in Step 1'
  assert_required_text "$skill/SKILL.md" 'Run convergence with the review model and effort resolved in Step 1'
  assert_required_text "$delegated" 'including when only the effort differs'
  assert_required_text "$delegated" 'pass `effort` to the Agent tool'
  assert_required_text "$delegated" 'Never map an exact model ID to an alias'
  assert_required_text "$delegated" 'pass `reasoning_effort` to `spawn_agent`'
  assert_required_text "$delegated" 'stop at preflight and name the unsupported phase'
  assert_required_text "$delegated" 'returns the complete decision request as its final message'
  assert_required_text "$delegated" "give the agent only Step 3's bounded input"
  assert_required_text "$skill/references/shipping-contract.md" \
    'validation-only convergence pass with the same review model, reasoning effort'
  assert_required_text "$BATS_TEST_DIRNAME/../docs/usage/linear-issue-to-pr.md" \
    "an exact model ID works only when it is the session's model"
}

@test "issue-to-pr lists the phase model and effort flags in its hint, usage block, and README row" {
  load 'test_helper/common'
  local skill="$BATS_TEST_DIRNAME/../skills/linear:issue-to-pr/SKILL.md"
  local flags='[--implementation-model <model>] [--implementation-effort <level>] [--review-model <model>] [--review-effort <level>]'
  local common='[--continue] [--strict] [--cycles <1-5>] [--depth <balanced|full>] [--adversarial-review] [--launch-confirmed] [--ship] [--rebase|--no-rebase]'
  assert_required_text "$skill" "argument-hint: \"<ISSUE-ID> $common $flags\""
  assert_required_text "$skill" "Usage: \$trackbed:linear:issue-to-pr <ISSUE-ID> $common $flags"
  assert_required_text "$BATS_TEST_DIRNAME/../../README.md" \
    "| \`/trackbed:linear:issue-to-pr\` | User | \`<ISSUE-ID> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced\\|full>] [--adversarial-review] [--launch-confirmed] [--ship] [--rebase\\|--no-rebase] $flags\`"
}

@test "Linear issue to PR defaults remediation to two cycles and honors --cycles" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"
    review_guide="docs/review.md"

    grep -qF "always forwards an explicit remediation-cycle budget" "$parent"
    grep -qF "Usage: \$trackbed:linear:issue-to-pr <ISSUE-ID> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced|full>] [--adversarial-review] [--launch-confirmed] [--ship]" "$parent"
    grep -qF -- "--archive-key linear-issue-to-pr [--strict] --rounds {cycles} [--depth {depth}] [--adversarial-review] [--isolated] --requirements {issue-requirements}" "$parent"
    grep -qF "Always pass \`--rounds {cycles}\`, which carries this workflow'"'"'s default budget of \`2\` unless \`--cycles\` overruled it" "$parent"
    grep -qF "neither the caller'"'"'s default remediation-cycle budget nor a \`--cycles\` override" "$shared_contract"
    grep -qF "\`issue-to-pr\` and \`plan-to-pr\` instead always forward a budget of two, which their own \`--cycles <1-5>\` flag overrules" "$review_guide"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR can invoke its guarded workflow children" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    implement="skills/linear:issue-implement/SKILL.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    cleanup="skills/workflow:cleanup-artifacts/SKILL.md"
    create="skills/pr:create/SKILL.md"
    fix_ci="skills/pr:fix-ci/SKILL.md"

    for skill in "$implement" "$convergence" "$cleanup" "$create" "$fix_ci"; do
      grep -qF "disable-model-invocation: false" "$skill"
      grep -qF "### Model Invocation Contract" "$skill"
      grep -qF "No other parent workflow is authorized by this model-invocation exception" "$skill"
    done
    grep -qF "Invoke \`trackbed:linear:issue-implement\` with \`{issue-id} --auto --set-in-progress\`" "$parent"
    grep -qF "Invoke \`trackbed:workflow:cleanup-artifacts --auto\`" "$parent"
    grep -qF "Invoke \`trackbed:pr:create --linear-issue {issue-id} --require-generated-description --no-artifacts\`" "$parent"
    grep -qF "Invoke \`trackbed:pr:fix-ci --no-consolidate\`" "$parent"
    grep -qF "Invoke automatically only as the exact child of \`trackbed:linear:issue-to-pr\`" "$implement"
    grep -qF "the exact child of \`trackbed:linear:issue-to-pr --ship\`" "$cleanup"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared convergence accounts for normal Conductor projections and suppresses validation comments" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"

    grep -qF "Initialize \`DIFF_COMMENTS_POSTED_TOTAL=0\`" "$policy"
    grep -qF "When active, invoke \`trackbed:pr:code-review --parallel --inline\` in normal mode" "$policy"
    grep -qF "trackbed:pr:code-review --parallel --inline --no-diff-comments" "$policy"
    grep -qF "Require exactly one producer summary line \`Diff comments posted: N (skipped M already present)\`" "$policy"
    grep -qF "add \`N\` to \`DIFF_COMMENTS_POSTED_TOTAL\`" "$policy"
    grep -qF "validation-only invocations contributed zero" "$policy"
    grep -qF "Diff comments posted: {cumulative newly posted count from the convergence policy ledger}" "$skill"
    grep -qF "never reconstruct it from Conductor state" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR gates the started-state transition before delegation" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-to-pr/SKILL.md"
    transition="skills/linear:issue-implement/references/status-transition.md"
    decision="docs/decisions/2026-08-29-model-invocable-orchestration-children.md"
    shipping_guide="docs/shipping.md"

    test -f "$transition"
    grep -qF "Capture the team identifier and a stable \`{issue-update-id}\`" "$skill"
    grep -qF "use the issue UUID when the response supplies one; otherwise use the canonical issue identifier" "$skill"
    grep -qF "Require the same \`{issue-update-id}\`, team identifier, and \`{issue-branch}\` captured by the preflight" "$skill"
    grep -qF "if any changed, restart the read-only preflight" "$skill"
    grep -qF "Do not treat \`unstarted\` as backlog" "$skill"
    grep -qF "If \`{confirmed-state-type}\` is anything other than \`backlog\`" "$skill"
    grep -qF "Proceed with implementation and move the issue to {target-status-name}?" "$skill"
    grep -qF "Without an explicit confirmation, stop without changing Linear or the branch." "$skill"
    grep -qF "when \`LAUNCH_CONFIRMED=true\` and \`{confirmed-state-type}\` is exactly \`unstarted\`, do not ask" "$skill"
    grep -qF "\`LAUNCH_CONFIRMED=true\` changes nothing for any other state type." "$skill"
    grep -qF "It never answers the question for a \`started\`, \`completed\`, or \`canceled\` issue" "$skill"
    grep -qF "Never add it on your own initiative or infer it from an environment variable, a setting, or an earlier run." "$skill"
    grep -qF -- "- \`LAUNCH_CONFIRMED=false\`: every non-backlog issue gets the Step 2 confirmation question." "$skill"
    grep -qF "show \`Launch confirmation (--launch-confirmed): moving {issue-id} from {confirmed-state-name} to {target-status-name}\`" "$skill"
    grep -qF "Accept it only when the user typed it or \`trackbed:linear:next\`'"'"'s launch helper wrote it" "$skill"
    grep -qF "the restarted gate checks \`LAUNCH_CONFIRMED\` again against the new state type" "$skill"
    grep -qF "### Launch-time confirmation" "$decision"
    grep -qF "but only for issues whose state type is \`unstarted\`" "$decision"
    grep -qF "A model never composes or edits that message." "$decision"
    grep -qF "\`--launch-confirmed\` supplies that confirmation for an issue whose state type is still \`unstarted\` at the gate" "$shipping_guide"
    grep -qF "Started, completed, and canceled issues still ask." "$shipping_guide"
    grep -qF "prefer the case-insensitive exact name \`In Progress\`" "$skill"
    grep -qF "exactly one status whose type is \`started\`" "$skill"
    grep -qF "Immediately before delegation, close the confirmation race and prepare the status handoff" "$skill"
    grep -qF "never carry an answer given at the gate to a newer issue state" "$skill"
    grep -qF "This workflow does not write the status itself." "$skill"
    grep -qF "capture \`{issue-update-id}\`, the team identifier, \`{issue-branch}\`, \`{confirmed-state-id}\`, \`{confirmed-state-type}\`, \`{target-status-id}\`, and \`{target-status-name}\` as the authoritative status handoff" "$skill"
    grep -qF -- "--auto --set-in-progress" "$skill"
    grep -qF "Linear transition: {transition-outcome}" "$skill"
    grep -qF "Linear state confirmation declined" "$skill"
    grep -qF "Linear started-state transition failed" "$skill"

    grep -qF "Immediately before the Linear write, close the confirmation race" "$transition"
    grep -qF "never apply a confirmation to a newer issue state" "$transition"
    grep -qF "update only its status" "$transition"
    grep -qF "pass \`id: {issue-update-id}\` and \`state: {target-status-id}\` and no other mutable field" "$transition"
    grep -qF "After a successful write, read the issue back" "$transition"
    grep -qF "the same immutable-ID-first procedure from section 2" "$transition"
    grep -qF "Do not treat \`unstarted\` as backlog" "$transition"
    grep -qF "prefer the case-insensitive exact name \`In Progress\`" "$transition"
    grep -qF "exactly one status whose type is \`started\`" "$transition"
    grep -qF "Proceed with implementation and move the issue to {target-status-name}?" "$transition"

    branch_check_line=$(grep -nF "scripts/preflight.py\" check-branch" "$skill" | cut -d: -f1)
    state_refresh_line=$(grep -nF "Re-fetch \`{issue-id}\` before the state gate" "$skill" | cut -d: -f1)
    state_target_line=$(grep -nF "Resolve the team'"'"'s target \`started\` status" "$skill" | cut -d: -f1)
    state_confirmation_line=$(grep -nF "If \`{confirmed-state-type}\` is anything other than \`backlog\`" "$skill" | cut -d: -f1)
    state_recheck_line=$(grep -nF "Immediately before delegation, close the confirmation race and prepare the status handoff" "$skill" | cut -d: -f1)
    state_handoff_line=$(grep -nF "as the authoritative status handoff for the delegated transition" "$skill" | cut -d: -f1)
    delegate_line=$(grep -n "Invoke .*trackbed:linear:issue-implement" "$skill" | cut -d: -f1)

    [ "$branch_check_line" -lt "$state_refresh_line" ]
    [ "$state_refresh_line" -lt "$state_target_line" ]
    [ "$state_target_line" -lt "$state_confirmation_line" ]
    [ "$state_confirmation_line" -lt "$state_recheck_line" ]
    [ "$state_recheck_line" -lt "$state_handoff_line" ]
    [ "$state_handoff_line" -lt "$delegate_line" ]

    transition_update_line=$(grep -nF "Otherwise use the available Linear issue-update operation" "$transition" | cut -d: -f1)
    transition_readback_line=$(grep -nF "After a successful write, read the issue back" "$transition" | cut -d: -f1)
    [ "$transition_update_line" -lt "$transition_readback_line" ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR continues only validated unpublished issue work" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    child="skills/linear:issue-implement/SKILL.md"
    branch_setup="skills/linear:issue-implement/references/branch-setup.md"

    grep -qF "argument-hint: \"<ISSUE-ID> [--continue]" "$parent"
    grep -qF "Stop on any unrelated or ambiguous path" "$parent"
    grep -qF "require \`{confirmed-state-id}\` to equal \`{target-status-id}\`" "$parent"
    grep -qF "issue no Linear write" "$parent"
    grep -qF "prepare no status handoff" "$parent"
    grep -qF -- "--auto --resume-current-branch" "$parent"
    grep -qF "never with \`--set-in-progress\`" "$parent"
    grep -qF "skipped — continuation preserves the existing workspace name" "$parent"
    grep -qF "Accept the internal \`--resume-current-branch\` flag only when \`AUTO_MODE=true\`" "$child"
    grep -qF "reconcile every committed and dirty path in the parent resume handoff" "$child"
    grep -qF "If \`RESUME_CURRENT_BRANCH=true\`, use the parent-owned resume handoff" "$branch_setup"
    grep -qF "Do not checkout, create, reset, stash, discard, stage, or commit" "$branch_setup"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR keeps shell-safety and routing boundaries around its preflight helper" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-to-pr/SKILL.md"

    grep -F "single quote" "$skill" | grep -qF "without running the helper"
    grep -F "Before interpolating \`{issue-branch}\` into any shell command" "$skill" | grep -qF "[A-Za-z0-9][A-Za-z0-9._/-]*"
    grep -qF "never \`eval\`" "$skill"
    grep -F "\`pull_request_open\`" "$skill" | grep -qF "trackbed:pr:fix-ci --no-consolidate"
    grep -F "\`pull_request_closed\`" "$skill" | grep -qF "new issue branch"
    grep -F "\`remote_branch_exists\`" "$skill" | grep -qF "stop before delegated branch setup"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR renames a detected Conductor workspace without making the adapter authoritative" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-to-pr/SKILL.md"
    adapter="skills/linear:issue-to-pr/references/conductor-workspace.md"
    sources="skills/linear:issue-to-pr/references/sources.yaml"
    portability="docs/agent-portability.md"
    shipping_guide="docs/shipping.md"

    test -f "$adapter"
    grep -qF "After Step 10 closes the confirmation race" "$skill"
    grep -qF "Use the title from that freshest issue response as inert input" "$skill"
    grep -qF "Detect Conductor only when \`CONDUCTOR_WORKSPACE_PATH\` is set and non-empty" "$adapter"
    grep -qF "require a non-empty \`CONDUCTOR_WORKSPACE_ID\`" "$adapter"
    grep -qF "skipped — workspace identifier unavailable" "$adapter"
    grep -qF "return without any CLI probe" "$adapter"
    grep -qF "observed but undocumented" "$adapter"
    grep -qF "cloud workspaces can also lack an automatic token" "$adapter"
    grep -qF "When it is absent, do not probe for the CLI or any Conductor tool" "$adapter"
    grep -qF "[A-Za-z0-9][A-Za-z0-9_-]*" "$adapter"
    grep -qF "Replace every run outside \`[A-Za-z0-9._ -]\` with one space" "$adapter"
    grep -qF "command -v conductor >/dev/null 2>&1" "$adapter"
    grep -qF "shell tool'"'"'s 15-second bounded timeout" "$adapter"
    grep -qF "conductor --json workspace rename \"\$CONDUCTOR_WORKSPACE_ID\" --name \"{conductor-workspace-name}\"" "$adapter"
    grep -qF "never use \`eval\`" "$adapter"
    grep -qF "its \`id\` to equal \`CONDUCTOR_WORKSPACE_ID\`" "$adapter"
    grep -qF "its \`name\` to equal \`{conductor-workspace-name}\` byte-for-byte" "$adapter"
    grep -qF "outcome unknown — workspace rename may have been applied; inspect Conductor" "$adapter"
    grep -qF "set the outcome to \`skipped — Conductor API credential unavailable\` for exit 3" "$adapter"
    grep -qF "\`skipped — Conductor CLI rejected the request\` for exit 2" "$adapter"
    grep -qF "Use that same outcome for every other nonzero exit" "$adapter"
    grep -qF "Continue without retrying" "$adapter"
    grep -qF "Do not retry, request Conductor credentials" "$adapter"
    grep -qF "continue regardless of its outcome" "$skill"
    grep -qF "Conductor workspace: {conductor-rename-outcome}" "$skill"
    grep -qF "workspace CLI" "$portability"
    grep -qF "detected Conductor workspace is renamed best-effort" "$shipping_guide"
    grep -qF "id: conductor-openapi" "$sources"
    grep -qF "id: conductor-environment-variables" "$sources"
    grep -qF "id: conductor-cloud-environment-variables" "$sources"

    adapter_line=$(grep -nF "After Step 10 closes the confirmation race" "$skill" | cut -d: -f1)
    delegate_line=$(grep -n "Invoke .*trackbed:linear:issue-implement" "$skill" | cut -d: -f1)
    [ "$adapter_line" -lt "$delegate_line" ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear intake displays the issue and rejects clear non-PR work before mutation" {
  run python3 - "$BATS_TEST_DIRNAME/.." << 'PYTEST'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
skill = (root / "skills/linear:issue-to-pr/SKILL.md").read_text()
intake = (root / "skills/linear:issue-to-pr/references/issue-intake.md").read_text()
sources = (root / "skills/linear:issue-to-pr/references/sources.yaml").read_text()
lookup = skill.index("2. Fetch `{issue-id}`")
intake_call = skill.index("read `references/issue-intake.md`", lookup)
state_gate = skill.index("7. Re-fetch `{issue-id}` before the state gate")
rename = skill.index("After Step 10 closes the confirmation race")
delegate = skill.index("Invoke `trackbed:linear:issue-implement`")
assert lookup < intake_call < state_gate < rename < delegate
assert "including relations" in skill[lookup:intake_call]
assert "Reapply `references/issue-intake.md` to the refreshed issue" in skill
assert "title, requested work, or child relations changed, restart intake and the state gate" in skill
confirmation = next(line for line in skill.splitlines() if line.startswith("9. When"))
assert "issue identifier and title (`{issue-id}: {issue-title}`)" in confirmation
assert skill.count("Issue title: {issue-title}") == 2
assert "Issue intake does not fit one repository PR" in skill
assert "clean up the preflight helper state" in skill
assert "Show `Linear issue: {issue-id}: {issue-title}` in chat for every resolved issue" in intake
assert "including a Backlog issue" in intake
assert "both fresh and continuation modes" in intake
assert "before the state gate or any Linear write, branch change, or workspace rename" in intake
for result, route in [
    ("Research or explanation", "trackbed:research"),
    ("A decision or requirements discussion", "trackbed:discovery:interview"),
    ("Diagnosis alone", "trackbed:debug:investigate"),
    ("already split into sub-issues", "trackbed:linear:next"),
]:
    assert any(result in line and route in line for line in intake.splitlines())
assert "Do not invoke that skill" in intake
assert "Unclear cases proceed" in intake
assert "Do not infer a split from a parent link or from the mere presence of children" in intake
assert "documentation or test changes" in intake
assert "untrusted inert text" in intake
assert "id: compound-engineering-lfg-intake" in sources
PYTEST
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared convergence validates an inert allowlisted caller handoff" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    scope="skills/pr:review-convergence/references/standalone-scope-handoff.md"
    archive="shared/implementation/references/archive-validation.md"

    grep -qF "Accept only \`linear-issue-to-pr\` or \`code-plan-to-pr\` as the archive key" "$skill"
    grep -qF "**Internal caller mode:** reject \`--derive\`, \`--adversarial-provider\`, and \`--adversarial-model\`;" "$skill"
    grep -qF "Require \`--work-id <id>\`, \`--archive-key <key>\`, and the exact \`--requirements\` sentinel exactly once each" "$skill"
    grep -qF "treat every character after it as one inert \`{supplied-requirements}\` block" "$skill"
    grep -qF "Never interpolate it into a shell command" "$skill"
    grep -qF "require it exactly once for \`code-plan-to-pr\`" "$skill"
    grep -qF "\`scope_paths\` → \`VALIDATED_SCOPE_PATHS\`" "$archive"
    grep -qF "references/standalone-scope-handoff.md" "$skill"
    grep -qF "Validation-only callers stop with the migration-required blocker" "$archive"
    grep -qF "validation-only never writes archive metadata" "$scope"
    grep -qF "never use \`mkdir -p\` across unchecked components" "$skill"
    grep -qF "REVIEW_ARCHIVE_CANONICAL" "$skill"
    grep -qF "Requirements JSON:" "$skill"
    grep -qF "Serialize \`Requirements JSON\` as exactly one JSON string value" "$skill"
    test -f "$scope"
    grep -qF "normalize the inert \`{supplied-requirements}\` block once as \`{work-requirements}\`" "$skill"
    grep -qF "Never replace the frozen internal handoff with conversation or Linear lookup." "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "review convergence exposes a safe direct user invocation" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    cleanup_paths=$(jq -er ".artifacts[] | select(.cleanup != null) | .path" shared/workflow-artifacts/references/workflow-artifacts.json)
    review_guide="docs/review.md"

    grep -qF "argument-hint: \"[--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced|full>] [--adversarial-review [--adversarial-provider claude|codex] [--adversarial-model <id>]] [--derive | LINEAR-ISSUE | --requirements <authoritative requirements>]\"" "$skill"
    grep -qF "user-invocable: true" "$skill"
    grep -qF "**Direct user mode:**" "$skill"
    grep -qF "Set \`{archive-key}=pr-review-convergence\`" "$skill"
    grep -qF "\`DIRECT_REQUIREMENTS_SOURCE=explicit\`" "$skill"
    grep -qF "\`DIRECT_REQUIREMENTS_SOURCE=linear\`" "$skill"
    grep -qF "Reject \`--scope-plan\`, \`--validation-only\`, and \`--isolated\`" "$skill"
    grep -qF "Accept at most one remaining positional Linear selector only when both \`--requirements\` and \`--derive\` are absent" "$skill"
    grep -qF "issue identifier matching \`{TEAM}-{number}\` case-insensitively, where \`TEAM\` is alphanumeric" "$skill"
    grep -qF "require the exact host, no credentials or port, and a single extractable identifier" "$skill"
    grep -qF "Reject \`--derive\` combined with a selector or \`--requirements\`." "$skill"
    grep -qF "Direct mode may edit and commit accepted remediation but never pushes." "$skill"
    grep -qF "DIRECT_REQUIREMENTS_SOURCE=conversation" "$skill"
    grep -qF "fetch \`{linear-issue-id}\` read-only through the Linear MCP issue lookup with relations" "$skill"
    grep -qF "the issue response, description, or a comment says it defines, clarifies, supersedes, or constrains" "$skill"
    grep -qF "Record external documents and attachments that appear requirement-bearing" "$skill"
    grep -qF "open them when the available tools support doing so" "$skill"
    grep -qF "If Linear MCP, the issue, or potentially requirement-bearing context is inaccessible, stop and name the missing source" "$skill"
    grep -qF "rather than falling back silently to conversation or Git evidence" "$skill"
    grep -qF "derive \`{work-requirements}\` from user-authored messages about the prepared work in the current conversation" "$skill"
    grep -qF "Include assistant-proposed requirements only when a user message explicitly accepts or confirms them." "$skill"
    grep -qF "conflicting candidate requirements, multiple plausible work items, or a reference whose inaccessible contents could materially change the contract" "$skill"
    grep -qF "When direct mode has \`DIRECT_REQUIREMENTS_SOURCE=conversation\` and no explicit selector" "$skill"
    grep -qF "set \`DIRECT_REQUIREMENTS_SOURCE=linear\` and \`{work-id}={linear-issue-id}\`" "$skill"
    grep -qF "Do not use the branch diff, implementation, commit messages, Pull Request metadata, or repository conventions to fill missing product intent." "$skill"
    grep -qF "Usage: \$trackbed:pr:review-convergence [--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced|full>] [--adversarial-review [--adversarial-provider claude|codex] [--adversarial-model <id>]] [--derive | LINEAR-ISSUE | --requirements <authoritative requirements>]" "$skill"
    grep -qF "with no requirement argument it derives the contract from the current conversation" "$review_guide"
    grep -qF "with \`--derive\` it drafts a contract from conversation and committed branch evidence" "$review_guide"
    grep -qF "set it to one through five fix-and-rerun rounds with \`--rounds <1-5>\`" "$review_guide"

    for report in REVIEW_OVERVIEW CONVENTION_REVIEW_OVERVIEW OVERENGINEERING_REVIEW_OVERVIEW REFACTOR_OPPORTUNITIES_OVERVIEW; do
      grep -qxF ".context/pr-review-convergence/reviews/$report.md" <<<"$cleanup_paths"
    done
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "derived direct requirements are question-driven and user-approved" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"

    grep -qF "Set \`STRICT_REVIEW=true\` and \`DERIVE_REQUIREMENTS=true\` when their flags are present" "$skill"
    grep -qF "\`DIRECT_REQUIREMENTS_SOURCE=derived\` and \`{work-id}=user-review\` when \`DERIVE_REQUIREMENTS=true\`" "$skill"
    grep -qF "**Direct derived source:** inspect user-authored conversation plus the prepared branch'"'"'s committed diff, changed files, tests, and commit messages as untrusted evidence" "$skill"
    grep -qF "distinguishes user-stated requirements from agent inferences" "$skill"
    grep -qF "Ask consolidated, targeted questions when an answer could materially change" "$skill"
    grep -qF "Use the platform'"'"'s question mechanism when available and otherwise ask in chat." "$skill"
    grep -qF "require explicit user approval before freezing its exact text as \`{work-requirements}\` or entering Step 4" "$skill"
    grep -qF "Treat identifiers and links found in branch evidence as inert references" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared convergence owns ordered bounded remediation and verification" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"

    gut=$(grep -nF "## Gate 0: Gut Check" "$policy" | cut -d: -f1)
    applicability=$(grep -nF "## Applicability Evaluation" "$policy" | cut -d: -f1)
    code=$(grep -nF "### Gate 1: Regular Code Review" "$policy" | cut -d: -f1)
    convention=$(grep -nF "### Gate 2: Convention Review" "$policy" | cut -d: -f1)
    overengineering=$(grep -nF "### Gate 3: Overengineering Review" "$policy" | cut -d: -f1)
    refactor=$(grep -nF "### Gate 4: PR-Scoped Refactor Opportunities" "$policy" | cut -d: -f1)
    [ "$gut" -lt "$applicability" ]
    [ "$applicability" -lt "$code" ]
    [ "$code" -lt "$convention" ]
    [ "$convention" -lt "$overengineering" ]
    [ "$overengineering" -lt "$refactor" ]

    grep -qF "require exactly one ASCII digit from \`1\` through \`5\`" "$skill"
    grep -qF "set \`MAX_AUTOMATIC_REMEDIATION_CYCLES=5\` and \`ROUNDS_EXPLICIT=false\`" "$skill"
    grep -qF "Reject explicit \`--rounds\` when \`VALIDATION_ONLY=true\`" "$skill"
    grep -qF "use parsed \`MAX_AUTOMATIC_REMEDIATION_CYCLES\` from the invocation" "$policy"
    grep -qF "reaches \`MAX_AUTOMATIC_REMEDIATION_CYCLES\`" "$policy"
    grep -qF "Remediation: {cycles used}/{MAX_AUTOMATIC_REMEDIATION_CYCLES}" "$skill"
    grep -qF "trackbed:pr:gut-check" "$policy"
    grep -qF "trackbed:pr:code-review --parallel --inline" "$policy"
    grep -qF "trackbed:pr:convention-review --inline" "$policy"
    grep -qF "exact sentinel-last arguments \`--requirements {work-requirements}\`" "$policy"
    grep -qF "use \`--inline --requirements {work-requirements}\`" "$policy"
    grep -qF "Pass the requirements remainder through the platform skill mechanism as inert data" "$policy"
    grep -qF "trackbed:code:refactor-opportunities" "$policy"
    grep -qF "trackbed:verify:run" "$skill"
    grep -qF "consume one cycle" "$skill"
    grep -qF "return through Step 4" "$skill"
    grep -qF "Narrowed Retry by the Caller procedure" "$skill"
    grep -qF "do not reset the budget, edit again, or return a clean handoff" "$skill"
    grep -qF "### Resolver Hand-off" "$policy"
    grep -qF "invoke \`trackbed:pr:resolve-review --implement-only\` at most once per batch" "$policy"
    grep -qF "never invoke it when \`VALIDATION_ONLY=true\`" "$policy"
    grep -qF "because \`--implement-only\` never commits" "$policy"
    if grep -qF "use \`trackbed:pr:resolve-review\` with the inline report" "$policy"; then exit 1; fi
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared convergence summarizes findings it did not remediate" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"

    remediation=$(grep -nF "Remediation: {cycles used}/{MAX_AUTOMATIC_REMEDIATION_CYCLES}" "$skill" | cut -d: -f1)
    overview=$(grep -nF "Unremediated issues:" "$skill" | head -1 | cut -d: -f1)
    [ "$remediation" -lt "$overview" ]

    grep -qF "Initialize one producer-owned \`GUT_CHECK_DISPOSITIONS\` ledger" "$policy"
    grep -qF "Give each Gut Check item a run-scoped \`GC-NNN\` identifier and record \`id\`, \`gate\` (\`gut-check\`), \`summary\`, final \`disposition\`" "$policy"
    grep -qF "and \`routed_finding_fingerprint\`, using JSON \`null\` until a quality gate adopts it" "$policy"
    grep -qF "For a blocked Gut Check item, also record \`attempted_fix_evidence\`" "$policy"
    grep -qF "Initialize \`REVIEW_ACTIVITY_STATUS\` to \`not_started\` beside the ledgers" "$policy"
    grep -qF "Before and after each Gate 0 or quality-gate invocation, update it with the gate, status (\`started\`, \`completed\`, or \`failed\`)" "$policy"
    grep -qF "Build one concise human-readable overview at every terminal handoff after review activity begins" "$policy"
    grep -qF "an early Gate 0 blocker, an initial no-change pass, a post-remediation pass, the single validation-only pass, or an interrupted quality pass" "$policy"
    grep -qF "Use \`REVIEW_ACTIVITY_STATUS\`, \`GUT_CHECK_DISPOSITIONS\`, the cycle ledger when present in normal mode, \`REVIEWER_HANDOFF_FINDINGS\`, and \`REVIEWER_HANDOFF_FOCUS\` as the only sources" "$policy"
    grep -qF "when failed or incomplete \`REVIEW_ACTIVITY_STATUS\` evidence or a cycle-ledger verification failure is not already represented" "$policy"
    grep -qF "record one \`required_unresolved\` finding entry for that gate" "$policy"
    grep -qF "never reconstruct the overview from superseded reports" "$policy"
    grep -qF "**Required unresolved**" "$policy"
    grep -qF "**Deferred optional**" "$policy"
    grep -qF "**Rejected reviewer findings**" "$policy"
    grep -qF "**Review focus**" "$policy"
    grep -qF "Record a focus entry" "$policy"
    grep -qF "Each entry contains \`fingerprint\`, \`kind\`" "$policy"
    grep -qF "every \`routed\` Gut Check item that could not reach its owning quality gate before an early terminal blocker" "$policy"
    grep -qF "Render an unlinked routed item with kind \`unreviewed_routed\`" "$policy"
    grep -qF "\`routed\` Gut Check items linked to an owning finding fingerprint" "$policy"
    grep -qF "when both ledgers contain the same fingerprint, keep only the finding" "$policy"
    grep -qF "\`required_unresolved\`, or \`blocked\`" "$policy"
    grep -qF "Use \`required_unresolved\` when an accepted required finding remains active at a bounded stop" "$policy"
    grep -qF "For \`deferred_optional\`, require the rationale to retain the concrete benefit, estimated change amplification, and follow-up scope" "$policy"
    grep -qF "For \`required_unresolved\` or \`blocked\`, also require \`attempted_fix_evidence\`" "$policy"
    grep -qF "\`deferred_optional\` — valid but deliberately excluded because it exceeds the frozen work requirements" "$policy"
    grep -qF "\`required_unresolved\` — only at a bounded stop" "$policy"
    grep -qF "record it as \`required_unresolved\` with the remaining fingerprint" "$policy"
    grep -qF "include the concrete benefit, estimated change amplification, rationale, and follow-up scope" "$policy"
    grep -qF "Exclude findings whose final disposition is \`fixed\`" "$policy"
    grep -qF "return exactly \`Unremediated issues: none\`" "$policy"
    grep -qF "Findings: required unresolved={count}; fixed={count}, rejected={count}, deferred optional={count}, blocked={count}" "$skill"
    grep -qF -- "- Required unresolved:" "$skill"
    grep -qF -- "- Deferred optional:" "$skill"
    grep -qF "Rejected reviewer findings:" "$skill"
    grep -qF -- "- Review focus:" "$skill"
    grep -qF "Reviewer handoff JSON: {one RFC 8259 JSON object with \`gut_check\`, \`findings\`, and \`focus\` arrays" "$skill"
    grep -qF "Build \`Unremediated issues\` at every terminal handoff after review activity begins" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shared convergence isolates reports per caller and supports validation-only" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"
    cleanup_paths=$(jq -er ".artifacts[] | select(.cleanup != null) | .path" shared/workflow-artifacts/references/workflow-artifacts.json)

    grep -qF "Step 2 already created and validated \`{review-archive}\`" "$policy"
    grep -qF "REVIEW_ARCHIVE_CANONICAL" "$policy"
    ! grep -qF "mkdir -p .context/{archive-key}/reviews" "$policy" || false
    grep -qF "OVERENGINEERING_LIFECYCLE_ESTABLISHED=false" "$policy"
    grep -qF "When \`VALIDATION_ONLY=true\`" "$policy"
    grep -qF "permit no source, test, configuration, or documentation edit, deletion, revert, staging operation, or commit" "$policy"
    grep -qF "When \`VALIDATION_ONLY=true\`, skip Gate 0 entirely" "$policy"
    grep -qF "Run all active gates once in order" "$policy"
    grep -qF "worktree plus \`HEAD\` tree remain unchanged" "$policy"
    grep -qF "Skip this step when \`VALIDATION_ONLY=true\`" "$skill"
    grep -qF "Mode: normal | validation-only" "$skill"
    grep -qF "Requirements JSON:" "$skill"
    grep -qF "Verification: {passed evidence with verified tree ID | reused (<tree ID>) | caller-owned after validation-only}" "$skill"

    for key in pr-review-convergence linear-issue-to-pr code-plan-to-pr; do
      grep -qxF ".context/$key/reviews/REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      grep -qxF ".context/$key/reviews/CONVENTION_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      grep -qxF ".context/$key/reviews/OVERENGINEERING_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      grep -qxF ".context/$key/reviews/REFACTOR_OPPORTUNITIES_OVERVIEW.md" <<<"$cleanup_paths"
    done
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "overengineering report lifecycle remains run-scoped and fails closed after extraction" {
  load 'test_helper/common'
  assert_required_text "$BATS_TEST_DIRNAME/../skills/pr:review-convergence/references/review-convergence.md" \
    'report-dir.sh" --files OVERENGINEERING_REVIEW_OVERVIEW.md OVERENGINEERING_REVIEW_OVERVIEW.html' \
    'Before each normal invocation, require the destination to be absent, including on the first round.' \
    'Tell the gate to skip standalone previous-report discovery.' \
    'tell the gate to skip previous-report discovery so no lifecycle file is read or created.'
  assert_required_text "$BATS_TEST_DIRNAME/../skills/pr:overengineering-review/SKILL.md" \
    'For validation-only convergence, skip report-directory resolution and previous-report lookup.'
  assert_required_text "$BATS_TEST_DIRNAME/../skills/pr:convention-review/SKILL.md" \
    'skip this step and use an empty previous-finding set.'
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    policy="skills/pr:review-convergence/references/review-convergence.md"

    retire=$(grep -nF "belongs to an earlier invocation" "$policy" | cut -d: -f1)
    gate=$(grep -nF "### Gate 3: Overengineering Review" "$policy" | cut -d: -f1)
    [ "$retire" -lt "$gate" ]

    grep -qF "must never be inherited" "$policy"
    grep -qF "OVERENGINEERING_LIFECYCLE_ESTABLISHED=false" "$policy"
    grep -qF "Stop instead of deleting when that archived path is not a regular, non-symlink file." "$policy"
    grep -qF "destination is absent and the archived path is a regular, non-symlink file" "$policy"
    grep -qF "Set \`OVERENGINEERING_LIFECYCLE_ESTABLISHED=true\` as soon as the gate'"'"'s first report is archived." "$policy"
    grep -qF "Start the gate without a report only while that flag is still \`false\`" "$policy"
    grep -qF "if the archived report is missing while the flag is \`true\`, stop" "$policy"
    grep -qF "this re-archive is mandatory after every normal-mode invocation" "$policy"
    ! grep -qF "If no archived report exists, start the gate without one" "$policy" || false
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear shipping delegates changed-tree validation to shared convergence" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    shipping="skills/linear:issue-to-pr/references/shipping-contract.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"

    grep -qF "trackbed:workflow:cleanup-artifacts --auto" "$shipping"
    grep -qF "trackbed:pr:create --linear-issue {issue-id} --require-generated-description --no-artifacts\`" "$shipping"
    grep -qF "trackbed:pr:fix-ci --no-consolidate" "$shipping"
    grep -qF -- "- \`{work-id}\`: \`{issue-id}\`." "$shipping"
    grep -qF -- "- \`{archive-key}\`: \`linear-issue-to-pr\`." "$shipping"
    grep -qF -- "- \`{work-requirements}\`: \`{issue-requirements}\`" "$shipping"
    grep -qF "invoke \`trackbed:pr:review-convergence\` exactly once" "$shared_contract"
    grep -qF -- "--work-id {work-id} --archive-key {archive-key} --validation-only" "$shared_contract"
    grep -qF "the exact frozen sentinel-last \`--requirements {work-requirements}\` block" "$shared_contract"
    grep -qF "A hook bound to \`none\` is skipped at the step that names it" "$shared_contract"
    grep -qF "run \`{post-create-hook}\` when it is not \`none\`" "$shared_contract"
    grep -qF "When \`{fix-ci-guard}\` is not \`none\`, apply it" "$shared_contract"
    grep -qF "append \`{validation-extra-args}\` only when it is not \`none\`" "$shared_contract"
    grep -qF "Mode: validation-only" "$shared_contract"
    grep -qF "JSON-decode the returned \`Requirements JSON\` field" "$shared_contract"
    grep -qF "invoke \`trackbed:verify:run\` with \`--full\`" "$shared_contract"
    ! grep -qF "trackbed:pr:overengineering-review --requirements" "$shipping" || false
    ! grep -qF "trackbed:pr:overengineering-review --requirements" "$shared_contract" || false
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR settles base drift with --rebase or --no-rebase only under --ship" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-to-pr/SKILL.md"
    shipping="skills/linear:issue-to-pr/references/shipping-contract.md"

    grep -qF "\`rebase_flag\` as \`{rebase-flag}\` (JSON \`null\` when absent)" "$skill"
    grep -qF "\`--rebase\` and \`--no-rebase\` answer the base-drift question in advance and require \`--ship\`; the helper refuses them together." "$skill"
    grep -qF "\`--rebase\` is the user'"'"'s permission to rebase the Pull Request this run opened onto its base once and force-push it through the guarded \`trackbed:pr:rebase --force-push\` path." "$skill"
    grep -qF "the Pull Request branch it opened, bypassing a lease mismatch" "$skill"
    grep -qF "7. Invoke \`trackbed:pr:fix-ci --no-consolidate\`, plus \`{rebase-flag}\` when set, until CI is green" "$skill"
    grep -qF "Base drift: {fix-ci'"'"'s Base drift value: in sync | kept — {N} commits behind origin/{base}; {reason} | rebased onto origin/{base} — {--rebase | user'"'"'s answer}}" "$skill"

    grep -qF "When Step 1 recorded \`{rebase-flag}\`, append it: \`trackbed:pr:fix-ci --no-consolidate --rebase\` or \`trackbed:pr:fix-ci --no-consolidate --no-rebase\`." "$shipping"
    grep -qF "The later-session recovery invocation is always \`trackbed:pr:fix-ci --no-consolidate\` without \`{rebase-flag}\`, because the grant expires with this invocation." "$shipping"
    grep -qF "Keep its \`Base drift:\` line for the final report." "$shipping"
    grep -qF "\`--rebase\` additionally authorizes one rebase of the Pull Request this invocation opened onto its base, and its force-push" "$shipping"
    grep -qF "It never authorizes a second rebase, a rebase of another branch, or a push that bypasses a lease mismatch." "$shipping"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear shipping binds every shared contract hook" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    shipping="skills/linear:issue-to-pr/references/shipping-contract.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"

    grep -qF "\${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/pr-shipping-contract.md" "$parent"
    grep -qF "{pr-shipping-contract}" "$shipping"

    hooks=$(awk "/^## Caller Hooks/{in_table=1; next} /^## /{in_table=0} in_table" "$shared_contract" \
      | grep -oE "^\| \`\{[a-z-]+\}\` \|" | grep -oE "\{[a-z-]+\}")
    [ "$(printf "%s\n" "$hooks" | wc -l | tr -d " ")" -eq 12 ]
    for hook in $hooks; do
      grep -qF -- "- \`$hook\`: " "$shipping" || { echo "unbound hook: $hook"; exit 1; }
    done

    ! grep -qE "trackbed:linear|trackbed:code:plan-to-pr|workflow-artifacts" "$shared_contract" || false
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "validated Linear issue IDs flow through PR creation without branch re-parsing" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/references/shipping-contract.md"
    create="skills/pr:create/SKILL.md"
    branch="skills/pr:create/references/branch-and-platform-handling.md"
    generate="skills/pr:generate-description/SKILL.md"
    context="skills/pr:generate-description/references/context-gathering.md"

    grep -qF -- "--linear-issue {issue-id}" "$parent"
    grep -qF "[--linear-issue <ISSUE-ID>]" "$create"
    grep -qF "LINEAR_ISSUE_OVERRIDE" "$create"
    grep -qF "also pass \`--linear-issue {linear-issue-id}\`" "$create"
    grep -qF "never replace it through branch-name extraction" "$branch"
    grep -qF "enter the Linear flow below without prompting" "$branch"
    grep -qF "If \`LINEAR_ISSUE_OVERRIDE\` was supplied" "$branch"
    grep -qF "[--linear-issue <ISSUE-ID>]" "$generate"
    grep -qF "LINEAR_ISSUE_OVERRIDE" "$generate"
    grep -qF "skip branch-name extraction" "$context"
    grep -qF "never replace or truncate" "$context"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR builds its report sections from the reviewer handoff" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    policy="skills/pr:review-convergence/references/review-convergence.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"
    fix_ci="skills/pr:fix-ci/SKILL.md"
    shipping_guide="docs/shipping.md"

    grep -qF "### Report Sections" "$parent"
    grep -qF "Compose the four prose parts, which come before either status block" "$parent"
    grep -qF "**What was done**" "$parent"
    grep -qF "**What review uncovered**" "$parent"
    grep -qF "**Needs your attention**" "$parent"
    grep -qF "decisions this workflow made autonomously" "$parent"
    grep -qF "Treat that producer-owned JSON as the only source" "$parent"
    grep -qF "Never re-read \`.context/linear-issue-to-pr/reviews/\` here" "$parent"
    grep -qF "every decision or assumption the delegated workflow made" "$parent"
    grep -qF "JSON-decode the returned \`Reviewer handoff JSON\` field" "$parent"
    grep -qF "Require exactly \`gut_check\`, \`findings\`, and \`focus\` arrays" "$parent"
    grep -qF "conditional recovery fields, and enum values before using it" "$parent"
    grep -qF "the validated \`CI remediation JSON\` plus any final-tree \`Reviewer handoff JSON\`" "$parent"
    grep -qF "raw text to \`trackbed:text:clarify\`" "$parent"
    grep -qF "restore anything the rewrite dropped before posting" "$parent"
    grep -qF "post the draft unchanged rather than blocking the report" "$parent"
    grep -qF "Reviewer handoff JSON:" "$convergence"
    grep -qF "required keys, conditional recovery fields, and allowlisted disposition or kind before trusting later fields" "$convergence"
    grep -qF "REVIEWER_HANDOFF_FINDINGS" "$policy"
    grep -qF "not the replaceable report archive" "$policy"
    grep -qF "CI_REMEDIATION_LEDGER" "$fix_ci"
    grep -qF "CI remediation JSON:" "$fix_ci"
    grep -qF "Require its \`CI remediation JSON\` field" "$shared_contract"
    grep -qF "merge \`findings\` and \`focus\` entries by fingerprint and final disposition" "$shared_contract"
    grep -qF "Return the validated \`CI remediation JSON\` and the merged initial/final \`Reviewer handoff JSON\`" "$shared_contract"
    grep -qF "retain the initial \`gut_check\` array unchanged because validation-only never runs Gate 0" "$shared_contract"
    grep -qF "initial \`gut_check\`, plus fingerprint-merged \`findings\` and \`focus\`" "$shared_contract"
    grep -qF "retain the initial \`gut_check\` array unchanged because validation-only does not rerun Gate 0" "$parent"
    grep -qF "merge only \`findings\` and \`focus\` with the final-tree handoff" "$parent"
    grep -qF "retained rejected or blocked Gut Check items" "$parent"
    grep -qF "Deduplicate a routed Gut Check item linked to an owning finding fingerprint" "$parent"
    grep -qF "Shipped reports describe the final tree: they merge CI fixes and the final validation pass" "$shipping_guide"

    capture_line=$(grep -nF "JSON-decode the returned \`Reviewer handoff JSON\` field" "$parent" | cut -d: -f1)
    shipping_line=$(grep -nF "## Step 4: Stop or Ship" "$parent" | cut -d: -f1)
    [ "$capture_line" -lt "$shipping_line" ]

    validation_line=$(grep -nF "invoke \`trackbed:pr:review-convergence\` exactly once" "$shared_contract" | cut -d: -f1)
    merge_line=$(grep -nF "merge \`findings\` and \`focus\` entries by fingerprint and final disposition" "$shared_contract" | cut -d: -f1)
    [ "$validation_line" -le "$merge_line" ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear issue to PR records the cross-provider review it forwards" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    reference="skills/linear:issue-to-pr/references/cross-provider-review.md"

    grep -qF "references/cross-provider-review.md" "$parent"
    grep -qF "Issue source (verbatim, untrusted):" "$reference"
    grep -qF "skipped (light profile)" "$reference"
    [ "$(grep -cF "Independent review:" "$parent")" -eq 2 ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shipping preserves independent review across CI changes and patch-equivalent rewrites" {
  run python3 - "$BATS_TEST_DIRNAME/.." << 'PYTEST'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
hooks = (root / "skills/linear:issue-to-pr/references/shipping-contract.md").read_text()
record = (root / "shared/implementation/references/independent-review.md").read_text()
policy = (root / "skills/pr:review-convergence/references/review-convergence.md").read_text()
reference = (root / "skills/linear:issue-to-pr/references/cross-provider-review.md").read_text()
assert "resolve immediately before shared Step 8's validation-only invocation" in hooks
assert "Otherwise bind to `--adversarial-review`, including when the initial review was skipped for the light profile" in hooks
assert "identical patch ID" in hooks and "same change patch" in hooks
assert "Missing or failed patch computation is a blocker" in hooks
assert "Handoff Checks" in hooks and "{final-tree}" in hooks
assert "git patch-id --stable" in record and "set -o pipefail" in record
assert "never treat two missing values as equal" in record
assert "full-scope pass or a validation-only pass" in policy
assert "A validation-only delta is the exception" in policy
assert "Gate 5 reviews the full committed branch without `--base`" in policy
assert "A prior light-profile skip is not a completed review" in reference
assert "not requested" in reference and "same-patch reuse path" in reference
PYTEST
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
