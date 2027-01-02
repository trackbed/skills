#!/usr/bin/env bats

load 'test_helper/common'

@test "Linear issue to PR freezes intent and delegates shared review convergence" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/linear:issue-to-pr/SKILL.md"
    preflight="skills/linear:issue-to-pr/references/delegated-skills.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    policy="'"$(review_convergence_policy)"'"
    readme="../README.md"
    review_guide="docs/review.md"

    test -f "$parent"
    test -f "$preflight"
    test -f "$convergence"
    test -f "$policy"
    pin "including one transferred from SIW" "$parent"
    pin "untransferred local SIW issues" "$parent"
    pin_absent "SIW-tracked issues" "$parent"
    pin "trackbed:linear:issue-implement" "$parent"
    pin "## Step 3: Freeze Linear Intent and Invoke Review Convergence" "$parent"
    pin "Compose \`{issue-requirements}\` once" "$parent"
    assert_concepts "$parent" "Invoke Linear Implementation" "before any" "mutation" "references/delegated-skills.md" "preflight" "SHIP_MODE=true" "publication children"
    assert_concepts "$preflight" "Required children" "do not|never" "start a child" "manually" "already moved"
    pin -- "--archive-key linear-issue-to-pr" "$parent"
    pin -- "--requirements {issue-requirements}" "$parent"
    pin "JSON-decode the returned \`Requirements JSON\` field" "$parent"
    pin "equal \`{issue-requirements}\` byte-for-byte" "$parent"
    pin "name: pr:review-convergence" "$convergence"
    pin "user-invocable: true" "$convergence"
    pin "disable-model-invocation: false" "$convergence"
    assert_concepts "$review_guide" "Review Convergence" "same phase" "trackbed:code:plan-to-pr"
    pin_absent "kramme:linear:issue-review" "$parent" "$convergence" "$readme" "$review_guide"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "issue-to-pr binds model and effort overrides to the phase launches and post-CI review" {
  local skill="$BATS_TEST_DIRNAME/../skills/linear:issue-to-pr"
  local delegated="$skill/references/delegated-skills.md"
  assert_concepts "$skill/SKILL.md" "Invoke Linear Implementation" "once" "implementation model" "effort" "Step 1"
  assert_concepts "$skill/SKILL.md" "Freeze Linear Intent" "run convergence" "review model" "effort" "Step 1"
  assert_concepts "$delegated" "Phase models" "launch a phase agent" "only the effort differs" "cannot honor" "stop at preflight" "unsupported phase"
  assert_required_text "$delegated" 'pass `effort` to the Agent tool'
  assert_concepts "$delegated" "Phase models" "never|do not" "map" "exact model ID" "alias"
  assert_required_text "$delegated" 'pass `reasoning_effort` to `spawn_agent`'
  assert_concepts "$delegated" "Phase models" "must not guess|never guess" "stops" "complete decision request" "final message" "for review" "only Step 3" "bounded input"
  assert_concepts "$skill/references/shipping-contract.md" "Hook Bindings" "CI changes the tree" \
    "validation-only" "same review model" "reasoning effort"
  assert_concepts "$BATS_TEST_DIRNAME/../docs/usage/linear-issue-to-pr.md" "^Options" "Claude Code" "alias" \
    "exact model ID" "only when it is the session's model|only if it is the session's model"
}

@test "issue-to-pr lists the phase model and effort flags in its hint, usage block, and README row" {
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

    assert_concepts "$parent" "Parse Arguments" "{cycles}" "--cycles" "always forwards" "budget" "rather than|instead of"
    pin "Usage: \$trackbed:linear:issue-to-pr <ISSUE-ID> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced|full>] [--adversarial-review] [--launch-confirmed] [--ship]" "$parent"
    pin -- "--archive-key linear-issue-to-pr [--strict] --rounds {cycles} [--depth {depth}] [--adversarial-review] [--isolated] --requirements {issue-requirements}" "$parent"
    assert_concepts "$parent" "Freeze Linear Intent" "always pass" "--rounds {cycles}" "default budget of \`2\`" "unless \`--cycles\`"
    assert_concepts "$shared_contract" "Prove the Final Pull Request State" "never forward|do not forward" "--rounds" "--cycles" "validation-only" "rejects a rounds override"
    assert_concepts "$review_guide" "Remediation Budget" "issue-to-pr" "plan-to-pr" "always forward" "budget of two" "--cycles <1-5>"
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
      pin "disable-model-invocation: false" "$skill"
      pin "### Model Invocation Contract" "$skill"
      assert_concepts "$skill" "Model Invocation Contract" "no other parent workflow" "authorized"
    done
    pin "Invoke \`trackbed:linear:issue-implement\` with \`{issue-id} --auto --set-in-progress\`" "$parent"
    pin "Invoke \`trackbed:workflow:cleanup-artifacts --auto\`" "$parent"
    pin "Invoke \`trackbed:pr:create --linear-issue {issue-id} --require-generated-description --no-artifacts\`" "$parent"
    pin "Invoke \`trackbed:pr:fix-ci --no-consolidate\`" "$parent"
    assert_concepts "$implement" "Model Invocation Contract" "automatically only|only automatically" "exact child" "trackbed:linear:issue-to-pr" "completed" "gates"
    pin "the exact child of \`trackbed:linear:issue-to-pr --ship\`" "$cleanup"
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
    policy="'"$(review_convergence_policy)"'"

    pin "Initialize \`DIFF_COMMENTS_POSTED_TOTAL=0\`" "$policy"
    assert_concepts "$policy" "Gate 1" "\`trackbed:pr:code-review --parallel --inline\`" "normal mode" "keep diff comments enabled"
    pin "trackbed:pr:code-review --parallel --inline --no-diff-comments" "$policy"
    assert_concepts "$policy" "Gate 1" "exactly one" "\`Diff comments posted: N (skipped M already present)\`"
    pin "add \`N\` to \`DIFF_COMMENTS_POSTED_TOTAL\`" "$policy"
    pin "validation-only invocations contributed zero" "$policy"
    pin "Diff comments posted: {cumulative newly posted count from the convergence policy ledger}" "$skill"
    assert_concepts "$skill" "Return the Convergence Handoff" "Diff comments posted" "only from" "ledger" "never reconstruct|do not reconstruct" "Conductor state"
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
    assert_concepts "$skill" "Invoke Linear Implementation" "stable \`{issue-update-id}\`" "team identifier" "issue UUID" "otherwise" "canonical issue identifier"
    assert_concepts "$skill" "Invoke Linear Implementation" "same \`{issue-update-id}\`" "team identifier" "{issue-branch}" "changed" "restart" "preflight"
    pin "Do not treat \`unstarted\` as backlog" "$skill"
    pin "If \`{confirmed-state-type}\` is anything other than \`backlog\`" "$skill"
    pin "Proceed with implementation and move the issue to {target-status-name}?" "$skill"
    assert_concepts "$skill" "Invoke Linear Implementation" "without an explicit confirmation|without explicit confirmation" "stop" "without changing Linear"
    assert_concepts "$skill" "Invoke Linear Implementation" "LAUNCH_CONFIRMED=true" "exactly \`unstarted\`, do not ask|exactly \`unstarted\`, never ask" "changes nothing" "other state type|other state types"
    assert_concepts "$skill" "Parse Arguments" "only when the user typed|only if the user typed" "trackbed:linear:next" "never add it|do not add it" "environment variable" "earlier run" "never answers|does not answer" "\`started\`" "\`completed\`" "\`canceled\`"
    assert_concepts "$skill" "Parse Arguments" "LAUNCH_CONFIRMED=false" "every" "non-backlog" "confirmation"
    pin "show \`Launch confirmation (--launch-confirmed): moving {issue-id} from {confirmed-state-name} to {target-status-name}\`" "$skill"
    assert_concepts "$skill" "Invoke Linear Implementation" "changed" "restart" "never carry|do not carry" "newer issue state" "LAUNCH_CONFIRMED" "again" "new state type"
    pin "### Launch-time confirmation" "$decision"
    assert_concepts "$decision" "Launch-time confirmation" "also answers" "trackbed:linear:issue-to-pr" "but only" "\`unstarted\`"
    assert_concepts "$decision" "Launch-time confirmation" "cloud-launch.py" "model" "never composes|does not compose" "edits" "message"
    assert_concepts "$shipping_guide" "Starting the Issue" "--launch-confirmed" "still \`unstarted\`" "started, completed, and canceled" "still ask"
    pin "prefer the case-insensitive exact name \`In Progress\`" "$skill"
    assert_concepts "$skill" "Invoke Linear Implementation" "only when|only if" "exactly one" "status whose type is \`started\`" "no unique target" "stop"
    assert_concepts "$skill" "Invoke Linear Implementation" "does not write the status" "--set-in-progress" "owns" "never issue a duplicate write|do not issue a duplicate write"
    assert_concepts "$skill" "Invoke Linear Implementation" "capture" "{issue-update-id}" "team identifier" "{issue-branch}" "{confirmed-state-id}" "{confirmed-state-type}" "{target-status-id}" "{target-status-name}" "authoritative status handoff"
    pin -- "--auto --set-in-progress" "$skill"
    pin "Linear transition: {transition-outcome}" "$skill"
    pin "Linear state confirmation declined" "$skill"
    pin "Linear started-state transition failed" "$skill"

    assert_concepts "$transition" "Close the confirmation race" "immediately before" "Linear write" "confirmation race"
    assert_concepts "$transition" "Close the confirmation race" "changed" "stop without writing" "never apply|do not apply" "newer issue state"
    pin "update only its status" "$transition"
    assert_concepts "$transition" "Close the confirmation race" "id: {issue-update-id}" "state: {target-status-id}" "no other mutable field" "do not resend|never resend"
    assert_concepts "$transition" "Close the confirmation race" "immutable-ID-first" "section 2" "same \`{issue-update-id}\`" "state ID" "state type"
    pin "Do not treat \`unstarted\` as backlog" "$transition"
    pin "prefer the case-insensitive exact name \`In Progress\`" "$transition"
    assert_concepts "$transition" "Resolve the target" "only when|only if" "exactly one" "status whose type is \`started\`" "no unique target" "stop"
    pin "Proceed with implementation and move the issue to {target-status-name}?" "$transition"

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

    pin "argument-hint: \"<ISSUE-ID> [--continue]" "$parent"
    assert_concepts "$parent" "Invoke Linear Implementation" "stop" "unrelated or ambiguous path" "--continue" "not permission" "other work"
    pin "require \`{confirmed-state-id}\` to equal \`{target-status-id}\`" "$parent"
    pin "issue no Linear write" "$parent"
    pin "prepare no status handoff" "$parent"
    pin -- "--auto --resume-current-branch" "$parent"
    pin "never with \`--set-in-progress\`" "$parent"
    pin "skipped — continuation preserves the existing workspace name" "$parent"
    assert_concepts "$child" "Model Invocation Contract" "\`--resume-current-branch\` flag only when \`AUTO_MODE=true\`|\`--resume-current-branch\` only when \`AUTO_MODE=true\`" "trackbed:linear:issue-to-pr --continue" "handoff" "reject"
    assert_concepts "$child" "Create Technical Plan" "RESUME_CURRENT_BRANCH=true" "reconcile" "every committed and dirty path" "handoff" "stop without modifying"
    pin "If \`RESUME_CURRENT_BRANCH=true\`, use the parent-owned resume handoff" "$branch_setup"
    assert_concepts "$branch_setup" "Check Current Git State" "do not|never" "checkout" "reset" "stash" "discard" "stage" "commit"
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

    grep -F "single quote" "$skill" | pin "without running the helper"
    grep -F "Before interpolating \`{issue-branch}\` into any shell command" "$skill" | pin "[A-Za-z0-9][A-Za-z0-9._/-]*"
    pin "never \`eval\`" "$skill"
    grep -F "\`pull_request_open\`" "$skill" | pin "trackbed:pr:fix-ci --no-consolidate"
    grep -F "\`pull_request_closed\`" "$skill" | pin "new issue branch"
    assert_concepts "$skill" "Invoke Linear Implementation" "\`remote_branch_exists\`" "stop" "before delegated branch setup"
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
    pin "After Step 10 closes the confirmation race" "$skill"
    assert_concepts "$skill" "Invoke Linear Implementation" "title" "freshest issue response" "inert" "rename attempt" "before delegation" "regardless of its outcome"
    assert_concepts "$adapter" "Conductor Workspace Naming" "only when \`CONDUCTOR_WORKSPACE_PATH\`|only if \`CONDUCTOR_WORKSPACE_PATH\`" "non-empty" "absent" "do not probe|never probe"
    pin "require a non-empty \`CONDUCTOR_WORKSPACE_ID\`" "$adapter"
    pin "skipped — workspace identifier unavailable" "$adapter"
    pin "return without any CLI probe" "$adapter"
    pin "observed but undocumented" "$adapter"
    assert_concepts "$adapter" "Conductor Workspace Naming" "exit 3" "\`skipped — Conductor API credential unavailable\`" "cloud workspaces" "automatic token" "same outcome" "every other nonzero exit"
    pin "[A-Za-z0-9][A-Za-z0-9_-]*" "$adapter"
    assert_concepts "$adapter" "Conductor Workspace Naming" "issue title" "untrusted" "replace every run" "[A-Za-z0-9._ -]" "one space"
    pin "command -v conductor >/dev/null 2>&1" "$adapter"
    pin "shell tool'"'"'s 15-second bounded timeout" "$adapter"
    pin "conductor --json workspace rename \"\$CONDUCTOR_WORKSPACE_ID\" --name \"{conductor-workspace-name}\"" "$adapter"
    pin "never use \`eval\`" "$adapter"
    pin "its \`id\` to equal \`CONDUCTOR_WORKSPACE_ID\`" "$adapter"
    pin "its \`name\` to equal \`{conductor-workspace-name}\` byte-for-byte" "$adapter"
    pin "outcome unknown — workspace rename may have been applied; inspect Conductor" "$adapter"
    pin "\`skipped — Conductor CLI rejected the request\` for exit 2" "$adapter"
    pin "Continue without retrying" "$adapter"
    pin "Do not retry, request Conductor credentials" "$adapter"
    pin "Conductor workspace: {conductor-rename-outcome}" "$skill"
    pin "workspace CLI" "$portability"
    pin "detected Conductor workspace is renamed best-effort" "$shipping_guide"
    pin "id: conductor-openapi" "$sources"
    pin "id: conductor-environment-variables" "$sources"
    pin "id: conductor-cloud-environment-variables" "$sources"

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
assert "Stop unless it is `ready-to-start`" in intake
assert "Leave Linear, Git and the workspace unchanged" in intake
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

    assert_concepts "$skill" "Parse the Invocation" "internal caller mode" "--work-id <id>" "--archive-key <key>" "--requirements" "exactly once each" "accept only \`linear-issue-to-pr\` or \`code-plan-to-pr\`" "--scope-plan <path>" "exactly once for \`code-plan-to-pr\`"
    pin "**Internal caller mode:** reject \`--derive\`, \`--adversarial-provider\`, and \`--adversarial-model\`;" "$skill"
    assert_concepts "$skill" "Parse the Invocation" "--requirements" "every character after it" "not as flags" "inert" "{supplied-requirements}" "never interpolate|do not interpolate" "shell command"
    pin "\`scope_paths\` → \`VALIDATED_SCOPE_PATHS\`" "$archive"
    pin "references/standalone-scope-handoff.md" "$skill"
    assert_concepts "$archive" "Migration and Revalidation" "validation-only callers" "stop" "migration-required"
    pin "validation-only never writes archive metadata" "$scope"
    assert_concepts "$skill" "Validate the Prepared Branch" "never use \`mkdir -p\`|do not use \`mkdir -p\`" "unchecked" "without following symlinks"
    pin "REVIEW_ARCHIVE_CANONICAL" "$skill"
    pin "Requirements JSON:" "$skill"
    assert_concepts "$skill" "Return the Convergence Handoff" "Requirements JSON" "exactly one JSON string" "RFC 8259"
    test -f "$scope"
    assert_concepts "$skill" "Freeze the Requirements" "linear-issue-to-pr" "{supplied-requirements}" "once" "{work-requirements}" "never replace|do not replace" "conversation" "Linear lookup"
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

    pin "argument-hint: \"[--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced|full>] [--adversarial-review [--adversarial-provider claude|codex] [--adversarial-model <id>]] [--derive | LINEAR-ISSUE | --requirements <authoritative requirements>]\"" "$skill"
    pin "user-invocable: true" "$skill"
    pin "**Direct user mode:**" "$skill"
    pin "Set \`{archive-key}=pr-review-convergence\`" "$skill"
    pin "\`DIRECT_REQUIREMENTS_SOURCE=explicit\`" "$skill"
    pin "\`DIRECT_REQUIREMENTS_SOURCE=linear\`" "$skill"
    pin "Reject \`--scope-plan\`, \`--validation-only\`, and \`--isolated\`" "$skill"
    assert_concepts "$skill" "Parse the Invocation" "direct user mode" "at most one" "positional Linear selector" "only when both|only if both" "--derive" "absent"
    assert_concepts "$skill" "Parse the Invocation" "{TEAM}-{number}" "case-insensitively" "alphanumeric" "linear.app" "exact host" "no credentials" "single extractable identifier"
    pin "Reject \`--derive\` combined with a selector or \`--requirements\`." "$skill"
    assert_concepts "$skill" "Parse the Invocation" "direct mode" "commit" "never pushes|does not push"
    pin "DIRECT_REQUIREMENTS_SOURCE=conversation" "$skill"
    assert_concepts "$skill" "Freeze the Requirements" "\`{linear-issue-id}\` read-only" "relations" "only when|only if" "supersedes" "constrains"
    assert_concepts "$skill" "Freeze the Requirements" "external documents" "attachments" "requirement-bearing" "open them" "tools support"
    assert_concepts "$skill" "Freeze the Requirements" "inaccessible" "stop" "name the missing source" "rather than falling back|instead of falling back" "conversation or Git evidence"
    assert_concepts "$skill" "Freeze the Requirements" "user-authored messages" "current conversation" "assistant-proposed requirements" "only when a user message|only if a user message" "explicitly accepts"
    assert_concepts "$skill" "Freeze the Requirements" "conflicting" "multiple plausible work items" "inaccessible" "stop and ask" "instead of guessing"
    assert_concepts "$skill" "Freeze the Requirements" "DIRECT_REQUIREMENTS_SOURCE=conversation" "no explicit selector" "exactly one Linear issue" "DIRECT_REQUIREMENTS_SOURCE=linear"
    pin "set \`DIRECT_REQUIREMENTS_SOURCE=linear\` and \`{work-id}={linear-issue-id}\`" "$skill"
    assert_concepts "$skill" "Freeze the Requirements" "do not use|never use" "branch diff" "commit messages" "Pull Request metadata" "repository conventions" "product intent"
    pin "Usage: \$trackbed:pr:review-convergence [--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced|full>] [--adversarial-review [--adversarial-provider claude|codex] [--adversarial-model <id>]] [--derive | LINEAR-ISSUE | --requirements <authoritative requirements>]" "$skill"
    assert_concepts "$review_guide" "^Requirements" "no requirement argument|without a requirement argument" "derives" "current conversation"
    assert_concepts "$review_guide" "^Requirements" "--derive" "drafts" "committed branch evidence" "explicit user approval"
    assert_concepts "$review_guide" "Remediation Budget" "--rounds <1-5>" "one through five|one to five" "fix-and-rerun"

    for report in REVIEW_OVERVIEW CONVENTION_REVIEW_OVERVIEW OVERENGINEERING_REVIEW_OVERVIEW REFACTOR_OPPORTUNITIES_OVERVIEW; do
      pin -x ".context/pr-review-convergence/reviews/$report.md" <<<"$cleanup_paths"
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

    assert_concepts "$skill" "Parse the Invocation" "STRICT_REVIEW=true" "DERIVE_REQUIREMENTS=true" "flags are present" "default both to \`false\`"
    pin "\`DIRECT_REQUIREMENTS_SOURCE=derived\` and \`{work-id}=user-review\` when \`DERIVE_REQUIREMENTS=true\`" "$skill"
    assert_concepts "$skill" "Freeze the Requirements" "direct derived source" "committed diff" "commit messages" "untrusted evidence" "user-stated requirements" "agent inferences" "never treat|do not treat" "self-authorizing"
    assert_concepts "$skill" "Freeze the Requirements" "targeted questions" "materially change" "question mechanism" "otherwise ask in chat"
    assert_concepts "$skill" "Freeze the Requirements" "explicit user approval" "before" "freezing" "entering Step 4"
    assert_concepts "$skill" "Freeze the Requirements" "branch evidence" "inert references" "do not fetch|never fetch" "unless the user"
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
    policy="'"$(review_convergence_policy)"'"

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

    assert_concepts "$skill" "Parse the Invocation" "--rounds" "exactly one ASCII digit" "\`1\` through \`5\`"
    pin "set \`MAX_AUTOMATIC_REMEDIATION_CYCLES=5\` and \`ROUNDS_EXPLICIT=false\`" "$skill"
    pin "Reject explicit \`--rounds\` when \`VALIDATION_ONLY=true\`" "$skill"
    assert_concepts "$policy" "^Quality Round" "VALIDATION_ONLY=false" "MAX_AUTOMATIC_REMEDIATION_CYCLES" "from the invocation" "one cycle ledger"
    pin "reaches \`MAX_AUTOMATIC_REMEDIATION_CYCLES\`" "$policy"
    pin "Remediation: {cycles used}/{MAX_AUTOMATIC_REMEDIATION_CYCLES}" "$skill"
    pin "trackbed:pr:gut-check" "$policy"
    pin "trackbed:pr:code-review --parallel --inline" "$policy"
    pin "trackbed:pr:convention-review --inline" "$policy"
    pin "exact sentinel-last arguments \`--requirements {work-requirements}\`" "$policy"
    pin "use \`--inline --requirements {work-requirements}\`" "$policy"
    assert_concepts "$policy" "Gate 3" "requirements" "platform skill mechanism" "inert data" "do not add shell quoting|never add shell quoting"
    pin "trackbed:code:refactor-opportunities" "$policy"
    pin "trackbed:verify:run" "$skill"
    assert_concepts "$skill" "Run Final Verification" "in-scope defect" "budget" "consume one cycle|spend one cycle" "return through Step 4|repeat Step 4"
    pin "Narrowed Retry by the Caller procedure" "$skill"
    assert_concepts "$skill" "Run Final Verification" "verification fails" "budget exhaustion" "do not reset the budget|never reset the budget" "clean handoff" "without explicit user approval"
    pin "## Resolver Hand-off" "$policy"
    assert_concepts "$policy" "Resolver Hand-off" "trackbed:pr:resolve-review --implement-only" "at most once per batch"
    pin "never invoke it when \`VALIDATION_ONLY=true\`" "$policy"
    pin "because \`--implement-only\` never commits" "$policy"
    pin_absent "use \`trackbed:pr:resolve-review\` with the inline report" "$policy" || exit 1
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
    policy="'"$(review_convergence_policy)"'"

    remediation=$(grep -nF "Remediation: {cycles used}/{MAX_AUTOMATIC_REMEDIATION_CYCLES}" "$skill" | cut -d: -f1)
    overview=$(grep -nF "Unremediated issues:" "$skill" | head -1 | cut -d: -f1)
    [ "$remediation" -lt "$overview" ]

    pin "Initialize one producer-owned \`GUT_CHECK_DISPOSITIONS\` ledger" "$policy"
    assert_concepts "$policy" "Reviewer Handoff Ledger" "each Gut Check item|every Gut Check item" "GC-NNN" "\`id\`" "\`gate\`" "\`summary\`" "\`disposition\`" "routed_finding_fingerprint" "\`null\`" "until a quality gate adopts"
    pin "For a blocked Gut Check item, also record \`attempted_fix_evidence\`" "$policy"
    pin "Initialize \`REVIEW_ACTIVITY_STATUS\` to \`not_started\` beside the ledgers" "$policy"
    assert_concepts "$policy" "Reviewer Handoff Ledger" "before and after each|before and after every" "quality-gate invocation" "\`started\`" "\`completed\`" "\`failed\`"
    assert_concepts "$policy" "Unremediated Issue Overview" "every terminal handoff|each terminal handoff" "after review activity" "early Gate 0 blocker" "no-change pass" "post-remediation pass" "validation-only pass" "interrupted quality pass"
    assert_concepts "$policy" "Unremediated Issue Overview" "REVIEW_ACTIVITY_STATUS" "GUT_CHECK_DISPOSITIONS" "REVIEWER_HANDOFF_FINDINGS" "REVIEWER_HANDOFF_FOCUS" "only sources" "never reconstruct|do not reconstruct" "superseded reports"
    assert_concepts "$policy" "Unremediated Issue Overview" "incomplete \`REVIEW_ACTIVITY_STATUS\`" "verification failure" "not already represented" "one \`required_unresolved\` finding"
    pin "**Required unresolved**" "$policy"
    pin "**Deferred optional**" "$policy"
    pin "**Rejected reviewer findings**" "$policy"
    pin "**Review focus**" "$policy"
    pin "Record a focus entry" "$policy"
    pin "Each entry contains \`fingerprint\`, \`kind\`" "$policy"
    assert_concepts "$policy" "Unremediated Issue Overview" "every \`routed\` Gut Check item|each \`routed\` Gut Check item" "could not reach" "early terminal blocker" "unreviewed_routed"
    assert_concepts "$policy" "Unremediated Issue Overview" "exclude" "\`fixed\`" "linked to an owning finding" "same fingerprint" "keep only the finding"
    pin "\`required_unresolved\`, or \`blocked\`" "$policy"
    assert_concepts "$policy" "Reviewer Handoff Ledger" "use \`required_unresolved\`" "accepted required finding" "bounded stop" "never mislabel|do not mislabel" "\`blocked\`"
    assert_concepts "$policy" "Reviewer Handoff Ledger" "\`deferred_optional\`" "rationale" "concrete benefit" "change amplification" "follow-up scope"
    pin "For \`required_unresolved\` or \`blocked\`, also require \`attempted_fix_evidence\`" "$policy"
    assert_concepts "$policy" "Strict Mode" "\`deferred_optional\`" "deliberately excluded" "exceeds the frozen" "concrete benefit" "change amplification" "follow-up scope"
    pin "\`required_unresolved\` — only at a bounded stop" "$policy"
    assert_concepts "$policy" "Bounded Stop" "\`required_unresolved\`" "remaining fingerprint" "attempted-fix evidence" "stop the workflow"
    pin "return exactly \`Unremediated issues: none\`" "$policy"
    pin "Findings: required unresolved={count}; fixed={count}, rejected={count}, deferred optional={count}, blocked={count}" "$skill"
    pin -- "- Required unresolved:" "$skill"
    pin -- "- Deferred optional:" "$skill"
    pin "Rejected reviewer findings:" "$skill"
    pin -- "- Review focus:" "$skill"
    pin "Reviewer handoff JSON: {one RFC 8259 JSON object with \`gut_check\`, \`findings\`, and \`focus\` arrays" "$skill"
    assert_concepts "$skill" "Return the Convergence Handoff" "Unremediated issues" "every terminal handoff|each terminal handoff" "after review activity"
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
    policy="'"$(review_convergence_policy)"'"
    cleanup_paths=$(jq -er ".artifacts[] | select(.cleanup != null) | .path" shared/workflow-artifacts/references/workflow-artifacts.json)

    pin "Step 2 already created and validated \`{review-archive}\`" "$policy"
    pin "REVIEW_ARCHIVE_CANONICAL" "$policy"
    pin_absent "mkdir -p .context/{archive-key}/reviews" "$policy"
    pin "OVERENGINEERING_LIFECYCLE_ESTABLISHED=false" "$policy"
    pin "When \`VALIDATION_ONLY=true\`" "$policy"
    assert_concepts "$policy" "^Quality Round" "VALIDATION_ONLY=true" "permit no" "edit" "deletion" "revert" "staging" "commit"
    pin "When \`VALIDATION_ONLY=true\`, skip Gate 0 entirely" "$policy"
    assert_concepts "$policy" "Validation-Only Gate Rule" "VALIDATION_ONLY=true" "read-only" "all active gates once" "in order"
    assert_concepts "$policy" "Validation-Only Completion" "only when|only if" "every applicable gate" "worktree" "\`HEAD\` tree" "remain unchanged"
    pin "Skip this step when \`VALIDATION_ONLY=true\`" "$skill"
    pin "Mode: normal | validation-only" "$skill"
    pin "Requirements JSON:" "$skill"
    pin "Verification: {passed evidence with verified tree ID | reused (<tree ID>) | caller-owned after validation-only}" "$skill"

    for key in pr-review-convergence linear-issue-to-pr code-plan-to-pr; do
      pin -x ".context/$key/reviews/REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      pin -x ".context/$key/reviews/CONVENTION_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      pin -x ".context/$key/reviews/OVERENGINEERING_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
      pin -x ".context/$key/reviews/REFACTOR_OPPORTUNITIES_OVERVIEW.md" <<<"$cleanup_paths"
    done
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "overengineering report lifecycle remains run-scoped and fails closed after extraction" {
  local policy
  policy="$(review_convergence_policy)"
  assert_required_text "$policy" \
    'report-dir.sh" --files OVERENGINEERING_REVIEW_OVERVIEW.md OVERENGINEERING_REVIEW_OVERVIEW.html'
  assert_concepts "$policy" "Quality-Loop Artifact Isolation" "before each normal invocation|before every normal invocation" \
    "destination to be absent" "first round" "standalone report" "stop"
  assert_concepts "$policy" "Gate 2" "trackbed:pr:convention-review --inline" "skip standalone previous-report discovery"
  assert_concepts "$policy" "Gate 3" "validation-only mode" "skip previous-report discovery" "no lifecycle file"
  assert_concepts "$BATS_TEST_DIRNAME/../skills/pr:overengineering-review/SKILL.md" "Collect the Diff" \
    "validation-only convergence" "skip" "report-directory resolution" "previous-report lookup"
  assert_concepts "$BATS_TEST_DIRNAME/../skills/pr:convention-review/SKILL.md" "Check for Previous Review" \
    "trackbed:pr:review-convergence" "--inline" "skip this step" "empty previous-finding set"
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    policy="'"$(review_convergence_policy)"'"

    retire=$(grep -nF "belongs to an earlier invocation" "$policy" | cut -d: -f1)
    gate=$(grep -nF "### Gate 3: Overengineering Review" "$policy" | cut -d: -f1)
    [ "$retire" -lt "$gate" ]

    pin "must never be inherited" "$policy"
    pin "OVERENGINEERING_LIFECYCLE_ESTABLISHED=false" "$policy"
    assert_concepts "$policy" "Quality-Loop Artifact Isolation" "stop instead of deleting" "archived path" "not a regular, non-symlink file"
    assert_concepts "$policy" "Quality-Loop Artifact Isolation" "restore it only when|restore it only if" "destination is absent" "regular, non-symlink file"
    assert_concepts "$policy" "Quality-Loop Artifact Isolation" "OVERENGINEERING_LIFECYCLE_ESTABLISHED=true" "first report is archived" "without a report only while|without a report only when" "still \`false\`" "archived report is missing" "flag is \`true\`" "stop"
    assert_concepts "$policy" "Quality-Loop Artifact Isolation" "re-archive" "mandatory" "every normal-mode invocation|each normal-mode invocation"
    pin_absent "If no archived report exists, start the gate without one" "$policy"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear shipping protects an owner-accepted revision through CI and recovery" {
  cd "$BATS_TEST_DIRNAME/.."
  local shipping=skills/linear:issue-to-pr/references/shipping-contract.md
  local skill=skills/linear:issue-to-pr/SKILL.md

  assert_concepts "$skill" "Stop or Ship" 'fix-ci-guard' 'before CI remediation' 'fresh review' 'recorded acceptance'
  assert_concepts "$shipping" "Hook Bindings" 'fix-ci-guard' 'only merging' 'none'
  assert_concepts "$shipping" "Hook Bindings" 'before every fix commit or push' 'stop before editing' 'rebase'
  assert_concepts "$shipping" "Hook Bindings" 'review' 'fresh recorded acceptance' 'exact tree' 'before publishing'
  assert_concepts "skills/pr:fix-ci/SKILL.md" "Identify the PR" 'Linear' 'fix-ci-guard' 'retries' 'stop' 'rebase' 'push'
  assert_concepts "$shipping" "Guarded Recovery" 'fix-ci-guard' 'accepted tree' 'acceptance source' 'live issue' 'current head' 'stop'
  assert_concepts "$skill" "Status Block" 'non-merge' 'replace' 'guarded recovery handoff'
}

@test "Linear shipping delegates changed-tree validation to shared convergence" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    shipping="skills/linear:issue-to-pr/references/shipping-contract.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"

    pin "trackbed:workflow:cleanup-artifacts --auto" "$shipping"
    pin "trackbed:pr:create --linear-issue {issue-id} --require-generated-description --no-artifacts\`" "$shipping"
    pin "trackbed:pr:fix-ci --no-consolidate" "$shipping"
    pin -- "- \`{work-id}\`: \`{issue-id}\`." "$shipping"
    pin -- "- \`{archive-key}\`: \`linear-issue-to-pr\`." "$shipping"
    pin -- "- \`{work-requirements}\`: \`{issue-requirements}\`" "$shipping"
    pin "invoke \`trackbed:pr:review-convergence\` exactly once" "$shared_contract"
    pin -- "--work-id {work-id} --archive-key {archive-key} --validation-only" "$shared_contract"
    pin "the exact frozen sentinel-last \`--requirements {work-requirements}\` block" "$shared_contract"
    assert_concepts "$shared_contract" "PR Shipping Contract" "hook bound to \`none\`" "skipped" "never invoke|do not invoke"
    assert_concepts "$shared_contract" "Prove the Initial Shipped Result" "after the proof passes" "\`{post-create-hook}\` when it is not \`none\`|\`{post-create-hook}\` unless it is \`none\`" "fails" "stop"
    pin "When \`{fix-ci-guard}\` is not \`none\`, apply it" "$shared_contract"
    assert_concepts "$shared_contract" "Prove the Final Pull Request State" "\`{validation-extra-args}\` only when it is not \`none\`|\`{validation-extra-args}\` unless it is \`none\`" "--validation-only"
    pin "Mode: validation-only" "$shared_contract"
    pin "JSON-decode the returned \`Requirements JSON\` field" "$shared_contract"
    pin "invoke \`trackbed:verify:run\` with \`--full\`" "$shared_contract"
    pin_absent "trackbed:pr:overengineering-review --requirements" "$shipping"
    pin_absent "trackbed:pr:overengineering-review --requirements" "$shared_contract"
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

    pin "\`rebase_flag\` as \`{rebase-flag}\` (JSON \`null\` when absent)" "$skill"
    assert_concepts "$skill" "Parse Arguments" "\`--rebase\`" "\`--no-rebase\`" "require \`--ship\`" "refuses them together" "once" "trackbed:pr:rebase --force-push"
    assert_concepts "$skill" "Parse Arguments" "\`--ship\` does not authorize|\`--ship\` never authorizes" "existing remote branch" "without \`--rebase\`" "Pull Request branch" "lease mismatch"
    assert_concepts "$skill" "Stop or Ship" "trackbed:pr:fix-ci --no-consolidate" "\`{rebase-flag}\` when set" "until CI is green"
    pin "Base drift: {fix-ci'"'"'s Base drift value: in sync | kept — {N} commits behind origin/{base}; {reason} | rebased onto origin/{base} — {--rebase | user'"'"'s answer}}" "$skill"

    pin "When Step 1 recorded \`{rebase-flag}\`, append it: \`trackbed:pr:fix-ci --no-consolidate --rebase\` or \`trackbed:pr:fix-ci --no-consolidate --no-rebase\`." "$shipping"
    assert_concepts "$shipping" "Hook Bindings" "recovery invocation" "without \`{rebase-flag}\`" "grant expires" "\`Base drift:\` line" "final report"
    assert_concepts "$shipping" "Additional Authorization" "\`--rebase\`" "one rebase" "force-push" "never authorizes|does not authorize" "second rebase" "another branch" "lease mismatch"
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

    pin "\${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/pr-shipping-contract.md" "$parent"
    pin "{pr-shipping-contract}" "$shipping"

    hooks=$(awk "/^## Caller Hooks/{in_table=1; next} /^## /{in_table=0} in_table" "$shared_contract" \
      | grep -oE "^\| \`\{[a-z-]+\}\` \|" | grep -oE "\{[a-z-]+\}")
    [ "$(printf "%s\n" "$hooks" | wc -l | tr -d " ")" -eq 12 ]
    for hook in $hooks; do
      grep -qF -- "- \`$hook\`: " "$shipping" || { echo "unbound hook: $hook"; exit 1; }
    done

    pin_absent -E "trackbed:linear|trackbed:code:plan-to-pr|workflow-artifacts" "$shared_contract"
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

    pin -- "--linear-issue {issue-id}" "$parent"
    pin "[--linear-issue <ISSUE-ID>]" "$create"
    pin "LINEAR_ISSUE_OVERRIDE" "$create"
    pin "also pass \`--linear-issue {linear-issue-id}\`" "$create"
    assert_concepts "$branch" "Select the feature branch" "LINEAR_ISSUE_OVERRIDE" "exact normalized value" "never replace|do not replace" "branch-name extraction"
    assert_concepts "$branch" "Detached HEAD" "LINEAR_ISSUE_OVERRIDE" "Linear flow" "without prompting"
    pin "If \`LINEAR_ISSUE_OVERRIDE\` was supplied" "$branch"
    pin "[--linear-issue <ISSUE-ID>]" "$generate"
    pin "LINEAR_ISSUE_OVERRIDE" "$generate"
    pin "skip branch-name extraction" "$context"
    pin "never replace or truncate" "$context"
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
    policy="'"$(review_convergence_policy)"'"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"
    fix_ci="skills/pr:fix-ci/SKILL.md"
    shipping_guide="docs/shipping.md"

    pin "### Report Sections" "$parent"
    assert_concepts "$parent" "Report Sections" "four prose parts" "before either status block"
    pin "**What was done**" "$parent"
    pin "**What review uncovered**" "$parent"
    pin "**Needs your attention**" "$parent"
    assert_concepts "$parent" "Report Sections" "**Needs your attention**" "open questions" "decisions this workflow made autonomously|autonomous decisions" "did not settle"
    assert_concepts "$parent" "Freeze Linear Intent" "producer-owned JSON" "only source" "never reconstruct|do not reconstruct" "archive"
    pin "Never re-read \`.context/linear-issue-to-pr/reviews/\` here" "$parent"
    assert_concepts "$parent" "Invoke Linear Implementation" "final report" "every decision or assumption" "delegated workflow" "question the issue left open"
    pin "JSON-decode the returned \`Reviewer handoff JSON\` field" "$parent"
    pin "Require exactly \`gut_check\`, \`findings\`, and \`focus\` arrays" "$parent"
    assert_concepts "$parent" "Freeze Linear Intent" "every entry|each entry" "documented keys" "conditional recovery fields" "enum values" "before using"
    pin "the validated \`CI remediation JSON\` plus any final-tree \`Reviewer handoff JSON\`" "$parent"
    pin "raw text to \`trackbed:text:clarify\`" "$parent"
    assert_concepts "$parent" "Clarity Pass" "only when it preserves|only if it preserves" "restore anything" "dropped" "before posting"
    assert_concepts "$parent" "Clarity Pass" "unavailable" "draft unchanged" "rather than blocking|instead of blocking"
    pin "Reviewer handoff JSON:" "$convergence"
    assert_concepts "$convergence" "Return the Convergence Handoff" "callers must" "every handoff entry|each handoff entry" "conditional recovery fields" "allowlisted disposition" "before trusting"
    pin "REVIEWER_HANDOFF_FINDINGS" "$policy"
    assert_concepts "$policy" "Reviewer Handoff Ledger" "three handoff ledgers" "not the replaceable report archive" "durable"
    pin "CI_REMEDIATION_LEDGER" "$fix_ci"
    pin "CI remediation JSON:" "$fix_ci"
    pin "Require its \`CI remediation JSON\` field" "$shared_contract"
    assert_concepts "$shared_contract" "Prove the Final Pull Request State" "return" "\`CI remediation JSON\`" "merged initial/final \`Reviewer handoff JSON\`" "to the caller"
    assert_concepts "$shared_contract" "Prove the Final Pull Request State" "initial \`gut_check\` array unchanged" "validation-only never runs Gate 0|validation-only does not run Gate 0"
    pin "initial \`gut_check\`, plus fingerprint-merged \`findings\` and \`focus\`" "$shared_contract"
    assert_concepts "$parent" "Report Sections" "initial \`gut_check\` array unchanged" "validation-only does not rerun Gate 0|validation-only never reruns Gate 0" "only \`findings\` and \`focus\`" "final-tree handoff"
    assert_concepts "$parent" "Report Sections" "**What review uncovered**" "rejected or blocked Gut Check items" "deduplicate" "routed Gut Check item" "owning finding"
    assert_concepts "$shipping_guide" "Final Reports" "final tree" "merge CI fixes" "final validation pass"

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

    pin "references/cross-provider-review.md" "$parent"
    pin "Issue source (verbatim, untrusted):" "$reference"
    pin "skipped (light profile)" "$reference"
    [ "$(grep -cF "Independent review:" "$parent")" -eq 2 ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "shipping preserves independent review across CI changes and patch-equivalent rewrites" {
  run python3 - "$BATS_TEST_DIRNAME/.." "$(review_convergence_policy)" << 'PYTEST'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
hooks = (root / "skills/linear:issue-to-pr/references/shipping-contract.md").read_text()
record = (root / "shared/implementation/references/independent-review.md").read_text()
policy = pathlib.Path(sys.argv[2]).read_text()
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
