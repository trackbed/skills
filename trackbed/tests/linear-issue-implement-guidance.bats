#!/usr/bin/env bats

load 'test_helper/common'

@test "linear issue implement maps referenced Linear context into research and plan" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-implement"

    test -f "$skill/SKILL.md"
    test -f "$skill/references/display-templates.md"
    test -f "$skill/assets/technical-plan.md"

	    pin "Local SIW work must be transferred to Linear first." "$skill/SKILL.md"
	    pin "run \`trackbed:siw:transfer-to-linear\` first" "$skill/SKILL.md"
	    pin_absent "kramme:siw:issue-implement" "$skill/SKILL.md"
	    pin "Reject direct, incomplete, mismatched, or duplicate use" "$skill/SKILL.md"
	    pin "Require current \`HEAD\`, committed paths, and dirty paths to equal the captured entry handoff" "$skill/references/branch-setup.md"

    branch_line=$(grep -nF "## Step 2: Branch Setup" "$skill/SKILL.md" | cut -d: -f1)
    reference_line=$(grep -nF "### 3.2 Map Referenced Linear Context" "$skill/SKILL.md" | cut -d: -f1)
    [ "$branch_line" -lt "$reference_line" ]
  '

  assert_required_contracts_registered \
    linear-issue-implement-reference-mapping \
    linear-issue-implement-display-template \
    linear-issue-implement-plan-template \
    linear-issue-implement-public-note

  [ "$status" -eq 0 ]
}

@test "owner review blocks completion and shipping until the decision covers the verified change" {
  cd "$BATS_TEST_DIRNAME/.."
  local contract=shared/linear/references/agent-readiness.md
  local skill=skills/linear:issue-implement/SKILL.md
  local parent=skills/linear:issue-to-pr/SKILL.md

  assert_concepts "$contract" "Owner review" 'launch confirmation' 'never grant' 'recorded' 'named owner' 'current work' 'verify requested changes'
  assert_concepts "$skill" "Recheck prerequisites and identify owner review" 'fresh and resumed' 'owner review' 'live evidence' 'blockers'
  assert_concepts "$skill" "Workflow Execution" 'Guided' 'Autonomous' '--auto' 'objective checks' 'decision request'
  assert_concepts "$skill" "Success Output" 'replace success output' 'publication suggestions' 'issue open' 'parent' 'Owner review: pending' 'not an implementation blocker'
  assert_concepts "$parent" "Invoke Linear Implementation" '--launch-confirmed' '--ship' 'acceptance' 'decision request'
  assert_concepts "$parent" "Invoke Linear Implementation" 'Owner review: none' 'recorded acceptance' 'verification of requested changes'
  assert_concepts "$parent" "Freeze Linear Intent" 'owner review' 'stop' 'conflicting' 'pending continues to review'
  assert_concepts "$parent" "Stop or Ship" 'pending' 'named action is merging' 'never merges'
  assert_concepts "$parent" "Stop or Ship" 'anything else' 'before cleanup' 'publication' 'recorded acceptance' 'rerun Step 3'
  assert_concepts "$contract" "Owner review" 'merging the Pull Request' 'publication can finish first' 'any other action' 'publication waits'
}

@test "a confirmation cannot carry stale prerequisites into a status write or workspace rename" {
  cd "$BATS_TEST_DIRNAME/.."
  local transition=skills/linear:issue-implement/references/status-transition.md
  local parent=skills/linear:issue-to-pr/SKILL.md

  assert_concepts "$transition" "Close the confirmation race" 'Step 1.4' 'relations' 'comments' 'prerequisite evidence' 'stop' 'ready-to-start'
  assert_text_order "$transition" 'Re-fetch `{ISSUE_ID}`' 'repeat Step 1.4'
  assert_text_order "$transition" 'repeat Step 1.4' 'If the freshly verified issue is already'
  assert_concepts "$parent" "Invoke Linear Implementation" 'after confirmation' 'issue-intake.md' 'relations' 'comments' 'prerequisite evidence' 'before workspace rename or delegation'
  assert_text_order "$parent" '10. Immediately before delegation' 'Reapply `references/issue-intake.md` after confirmation'
  assert_text_order "$parent" 'Reapply `references/issue-intake.md` after confirmation' 'read `references/conductor-workspace.md`'
}

@test "prerequisites are checked before Linear or Git changes" {
  cd "$BATS_TEST_DIRNAME/.."
  local skill=skills/linear:issue-implement/SKILL.md
  local intake=skills/linear:issue-to-pr/references/issue-intake.md
  local check transition branch

  assert_concepts "$skill" "Check Prerequisites Before Any Change" 'ready-to-start' 'stop before the status transition and branch setup'
  assert_concepts "$intake" "Issue Intake" 'comments' 'startability' 'stop unless' 'ready-to-start'
  check=$(grep -n '^### 1.4 Check Prerequisites' "$skill" | cut -d: -f1)
  transition=$(grep -n '^### 1.5 Apply the Authorized Status Transition' "$skill" | cut -d: -f1)
  branch=$(grep -n '^## Step 2: Branch Setup' "$skill" | cut -d: -f1)
  [ "$check" -lt "$transition" ]
  [ "$transition" -lt "$branch" ]
}

@test "linear issue implement transitions Linear only under --set-in-progress" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:issue-implement/SKILL.md"
    transition="skills/linear:issue-implement/references/status-transition.md"
    templates="skills/linear:issue-implement/references/display-templates.md"
    parent="skills/linear:issue-to-pr/SKILL.md"

    test -f "$transition"

    pin "argument-hint: \"<ISSUE-ID> [--auto] [--set-in-progress]\"" "$skill"
    pin "If \`--set-in-progress\` is present, set \`SET_IN_PROGRESS=true\`" "$skill"
    pin "reject it together with \`--resume-current-branch\`" "$skill"
    pin "Default \`SET_IN_PROGRESS=false\`, which leaves every Linear workflow status untouched." "$skill"
    pin "A model caller may pass \`--set-in-progress\` only as that exact gated parent" "$skill"
    pin "### 1.5 Apply the Authorized Status Transition" "$skill"
    pin "read \`references/status-transition.md\` and follow it completely before Step 2" "$skill"
    pin "The Step 1.5 status transition is the only Linear write in this skill" "$skill"
    pin "Linear transition: {transition-outcome}" "$templates"

    pin "It is the only Linear write in this skill." "$transition"
    pin "never edit the title, description, labels, assignee, project, estimate, or any other mutable field" "$transition"
    pin "In delegated mode, skip this section" "$transition"
    pin "\`AUTO_MODE=true\` does not remove this confirmation." "$transition"
    pin "Classify the invocation by the presence of a parent-owned status handoff, never by \`AUTO_MODE\`" "$transition"
    pin "In direct invocation, prove the worktree can still reach branch setup before writing" "$transition"
    pin "so a moved issue is never left without its branch" "$transition"
    pin "the parent treats a delegated failure as a workflow failure" "$transition"
    pin "Capture \`{transition-outcome}\` for Step 8'"'"'s success output" "$transition"
    pin "set \`{transition-outcome}\` to \`not requested (--set-in-progress was not supplied)\`" "$skill"
    pin "already {target-status-name} (continuation; no transition performed)" "$parent"

    pin -- "{issue-id} --auto --set-in-progress" "$parent"

    transition_line=$(grep -nF "### 1.5 Apply the Authorized Status Transition" "$skill" | head -n1 | cut -d: -f1)
    branch_line=$(grep -nF "## Step 2: Branch Setup" "$skill" | head -n1 | cut -d: -f1)
    [ "$transition_line" -lt "$branch_line" ]

  '

  local implementation="$BATS_TEST_DIRNAME/../skills/linear:issue-implement/SKILL.md"
  assert_required_text "$implementation" 'once no blocking ambiguity remains'
  assert_required_text "$implementation" 'For a delegated run this is the parent handoff'
  assert_required_contracts_registered linear-issue-implement-status-transition

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "linear issue implement loads tools, shows the issue, bounds fixes, and verifies outside criteria" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    dir="skills/linear:issue-implement"
    skill="$dir/SKILL.md"
    errors="$dir/references/error-handling.md"
    transition="$dir/references/status-transition.md"
    workflows="$dir/references/implementation-workflows.md"
    plan="$dir/assets/technical-plan.md"

    pin "load the Linear tools through the host'"'"'s tool discovery and make one real call first" "$skill"
    pin "load its Linear tools through the host'"'"'s tool discovery" "$errors"
    pin "and make one real Linear call" "$errors"
    pin "Only when discovery finds no Linear tools, or that call fails with a connection error" "$errors"
    pin "An authentication error is the \"Authentication\" case and a not-found result is the \"Not found\" case below, not a disconnected server" "$errors"
    pin_absent "Linear MCP operations unavailable: Linear MCP server is not connected" "$errors"

    pin "As soon as the fetch succeeds, display \`Linear issue: {identifier} — {title}\`" "$skill"
    pin "before the Step 1.5 status write and before any Step 2 branch change" "$skill"
    show_line=$(grep -nF "**Show the issue before changing anything.**" "$skill" | head -n1 | cut -d: -f1)
    fetch_line=$(grep -nF "### 1.2 Fetch Issue Details" "$skill" | head -n1 | cut -d: -f1)
    transition_line=$(grep -nF "### 1.5 Apply the Authorized Status Transition" "$skill" | head -n1 | cut -d: -f1)
    [ "$fetch_line" -lt "$show_line" ]
    [ "$show_line" -lt "$transition_line" ]
    pin "includes the issue identifier and title, current state name and type" "$transition"

    pin "**Stop after two failed fixes for the same check.** Do not try a third edit." "$workflows"
    pin "Name the belief both attempts relied on" "$workflows"
    pin "and re-check it against the source" "$workflows"
    pin "If it was wrong and correcting it stays within the issue'"'"'s scope, correct it and note the change" "$workflows"
    pin "Otherwise stop with a blocker that names the check, both attempts, and the belief that failed" "$workflows"
    pin "the two-failed-fixes stop in step 3 applies here too" "$workflows"

    pin "Ensure every in-repository acceptance criterion is met, and mark each one met only from evidence for it" "$workflows"
    pin_absent "{criterion not yet met}" "$workflows"
    pin "For a criterion that lives outside the repository" "$workflows"
    pin "Mark it met only from what the live system shows through an available tool; otherwise list it as pending user action" "$workflows"
    pin "Pending user action:" "$workflows"
    pin "| Requirement | Technical Implementation | Verified In |" "$plan"

    pin "after a context reset or compaction, when drift symptoms appear" "$workflows"
    pin "Order each task'"'"'s new or changed interface and the tests that pin it before the implementation behind it" "$workflows"
    pin "Order each new or changed interface and the tests that pin it before the implementation behind it" "$workflows"
    interface_line=$(grep -nF "Define {interface for task 1} and add the tests that pin it" "$workflows" | head -n1 | cut -d: -f1)
    implement_line=$(grep -nF "Implement {task 1 from requirements} behind that interface" "$workflows" | head -n1 | cut -d: -f1)
    [ "$interface_line" -lt "$implement_line" ]
    pin "an implementation-only task skips its interface item and keeps a test item after its implementation" "$workflows"
    pin_absent "Add tests for {task 1}" "$workflows"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
