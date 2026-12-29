#!/usr/bin/env bats

load test_helper/common

@test "Linear backlog refine is read-only unless --apply is approved per batch" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"
    rubric="skills/linear:backlog-refine/references/refinement-rubric.md"

    test -f "$skill"
    test -f "$rubric"
    pin "name: linear:backlog-refine" "$skill"
    pin "disable-model-invocation: true" "$skill"
    pin "user-invocable: true" "$skill"
    pin "MISSING REQUIREMENT: Linear MCP is required to refine the backlog" "$skill"
    pin "Nothing in Linear changes unless the user passed \`--apply\` and approves a batch." "$skill"
    pin "Apply a batch only after an explicit yes" "$skill"
    pin "re-fetch the issue and abort that write when its state, title, or description changed since grading" "$skill"
    pin "The workflow does not perform a Linear archive operation." "$skill"
    pin "Do not refine issues someone is already working on." "$skill"
    pin "references/refinement-rubric.md" "$skill"
    pin "trackbed:linear:issue-define" "$skill"
    pin "trackbed:linear:next" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine --all exhausts matching backlog pages" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"

    pin -- "[--limit <n>|--all]" "$skill"
    pin "Default 200, maximum 400." "$skill"
    pin "Reject \`--all\` combined with \`--limit\`" "$skill"
    pin "Follow every cursor for every selected backlog state" "$skill"
    pin "The team, backlog state, project, and label filters still apply." "$skill"
    pin "Full coverage requires exhausting every matching backlog page and grading and recording every collected match." "$skill"
    pin "read \`references/full-backlog-report.md\` before fetching" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine --all verifies saved report coverage across batches" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    report="skills/linear:backlog-refine/references/full-backlog-report.md"

    pin "before loading another batch" "$report"
    pin "including issues in different batch files" "$report"
    pin "every collected issue has exactly one readable final row" "$report"
    pin "required evidence and drafts are present" "$report"
    pin "Claim full coverage only when all matching pages were exhausted, the cross-batch conflict search is complete, and all collected identifiers reconcile with the saved final rows." "$report"
    pin "report partial coverage with the reason and affected scope" "$report"
    pin "Keep the detailed rows, drafts, evidence, and conflict identifiers in the files." "$report"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine rubric guards cancel and split decisions" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"
    rubric="skills/linear:backlog-refine/references/refinement-rubric.md"

    pin "Proposing \`cancel\` just because an issue is old while it carries priority, a customer need, or blocks other work." "$skill"
    pin "require evidence of oversized scope before proposing a split." "$rubric"
    pin "Shared labels, the same project, or overlapping keywords alone make issues \`related\`, not duplicates." "$rubric"
    pin "do not include file paths, line numbers, or internal helper or class names" "$rubric"
    pin "Split children must each be independently shippable" "$rubric"
    pin "persist every approved prerequisite as a \`blockedBy\` relation on the dependent child" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine distinguishes completed work from canceled work" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"
    rubric="skills/linear:backlog-refine/references/refinement-rubric.md"

    pin "\`resolution-evidence\`: \`delivered\`" "$skill"
    pin "first-match order: delivered work is \`complete\`, cancellation-supported work is \`cancel\`, then duplicates are \`merge\`" "$skill"
    pin "Never route an issue with \`resolution-evidence = delivered\` to \`cancel\`." "$skill"
    pin "move the issue to the team'"'"'s completed state" "$skill"
    pin "move the issue to the team'"'"'s canceled state" "$skill"
    pin "Never move an issue with verified delivery evidence to the canceled state." "$skill"
    pin "re-fetch the issue with relations and re-fetch the comments" "$skill"
    pin "repeat any cited repository or Pull Request check" "$skill"
    pin "Canceling delivered work" "$skill"
    pin "It never treats delivered work as obsolete" "$rubric"
    pin "For a parent, its own requested outcome or acceptance criteria must be delivered and every required child must be complete." "$rubric"
    pin "explicitly identifies that child as optional, a follow-up, or out of scope" "$rubric"
    pin "\`resolution-evidence = delivered\` | \`complete\`" "$rubric"
    pin "\`resolution-evidence = cancel-supported\` | \`cancel\`" "$rubric"
    pin "For a parent, its own requested outcome or acceptance criteria and every required child must be complete." "$skill"
    pin "Group proposed changes into batches by action type in this order: \`merge\`, \`complete\`, \`cancel\`, \`rewrite\`, and \`split\`." "$skill"
    pin "After a merge changes the canonical issue, re-fetch and re-grade it, replace its grading snapshot, and present its recomputed action in a new batch for fresh confirmation." "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine targets agent-ready issues without inventing decisions" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"
    rubric="skills/linear:backlog-refine/references/refinement-rubric.md"
    contract="shared/linear/references/agent-readiness.md"

    pin "an autonomous agent (for example \`trackbed:linear:issue-to-pr\`) can pick them up and deliver quality work" "$skill"
    pin "\`agent-readiness\`: \`agent-ready\`, \`agent-ready-with-owner-review\`, \`needs-refinement\`, or \`human-only\`" "$skill"
    pin "Agent-ready now (verified specifications): {a} | projected after applying validated drafts: {b} | human-only: {c}" "$skill"
    pin "missing decisions are an \`ask\`, not a guess" "$skill"
    pin "## Agent-Readiness" "$rubric"
    pin "Acceptance criteria are verifiable by running something" "$contract"
    pin "Decisions are made" "$contract"
    pin "Done is detectable" "$contract"
    pin "do not force them toward \`agent-ready\`" "$contract"
    pin "Never promote an issue while required evidence is unknown." "$contract"
    pin "report startability separately: \`ready-to-start\`, \`awaiting-prerequisite\` with identifiers, or \`unknown\` with the missing evidence" "$skill"
    pin "Only \`ready-to-start\` issues are eligible for immediate implementation." "$contract"
    pin "Never invent decisions, criteria, or product intent" "$rubric"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine counts owner review separately and checks acceptance before completion" {
  cd "$BATS_TEST_DIRNAME/../skills/linear:backlog-refine"
  assert_concepts SKILL.md "Workflow" 'either ready grade' 'keep' 'human-only'
  assert_concepts SKILL.md "Workflow" 'each ready grade' 'startability totals separately' 'linear:next {team}` for both ready grades' '--autonomous-only' 'autonomous work only'
  assert_concepts SKILL.md "Workflow" 'owner review' 'without evidence' 'never' 'delivered' 'complete'
  assert_concepts SKILL.md "Workflow" 'complete' 'before changing state' 're-verify' 'owner acceptance'
  assert_concepts references/refinement-rubric.md "Agent-Readiness" 'rewrite' 'split child' 'pause point' 'duplicate merges'
}

@test "Linear backlog refine explicitly searches for conflicting issues and reports them" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:backlog-refine/SKILL.md"

    pin "**Search for conflicts.** Explicitly search the graded set for issues that contradict each other or pull in different directions, whether from a product or a technical perspective" "$skill"
    pin "Start from the clusters, but compare across them too" "$skill"
    pin "Compare every pair of issues that change the same surface" "$skill"
    pin "Treat an issue graded \`delivered\` as current behavior" "$skill"
    pin "Before calling a conflict unresolved, read the comments of every issue it involves" "$skill"
    pin "every unresolved \`contradiction\` as a failing \`Decisions are made\` item on each issue whose outcome it contests" "$skill"
    pin "Either ready grade becomes \`needs-refinement\` and startability becomes \`n/a\` when contested." "$skill"
    pin "settle a conflict between issues on the owner'"'"'s behalf" "$skill"
    pin "Canceling one side of an unresolved conflict because of the conflict." "$skill"
    pin "A competing approach to the same outcome is unique detail; carry it over as an open decision." "$skill"
    pin "ask it once for the whole conflict" "$skill"
    pin "For every unresolved contradiction that is not independently \`delivered\`, \`cancel-supported\`, or a duplicate being merged, \`ask\` takes precedence over \`split\`, \`rewrite\`, and \`keep\`" "$skill"
    pin "for every remaining issue in an unresolved contradiction, use the conflict-wide \`ask\` before \`split\`, \`rewrite\`, or \`keep\`" "$skill"
    pin "Unresolved conflicts: contradiction {x} | divergence {y}" "$skill"
    pin "{search scope: what the search compared and what it could not" "$skill"
    pin "Omit empty sections except \`Conflicts\`" "$skill"
    pin "Name the conflict key beside every issue a conflict involves" "$skill"
    pin "say not to pick them until the decision is recorded in Linear" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine rubric grades conflicts without settling them" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    rubric="skills/linear:backlog-refine/references/refinement-rubric.md"

    pin "## Conflicts" "$rubric"
    pin "| \`contradiction\` | The issues cannot all be delivered as written" "$rubric"
    pin "| \`divergence\` | Each issue can be delivered, but together they push the same surface" "$rubric"
    pin "Product: opposite changes to the same behavior" "$rubric"
    pin "Technical: one issue removes, deprecates, or migrates away from" "$rubric"
    pin "overlaps that sequencing or a wording update reconciles without choosing between outcomes" "$rubric"
    pin "Shared keywords or labels alone never establish a conflict." "$rubric"
    pin "an earlier decision that a newer issue challenges leaves the conflict open" "$rubric"
    pin "A conflict alone is never cancellation evidence." "$rubric"
    pin "A \`contradiction\` fails \`Decisions are made\` for every issue whose outcome it contests" "$rubric"
    pin "A \`divergence\` alone fails no checklist item" "$rubric"
    pin "do not pick a side, cite the conflict as a reason to \`cancel\` either side, or write the choice into a draft" "$rubric"
    pin "Unresolved \`contradiction\` after terminal and duplicate checks" "$rubric"
    pin "A competing approach to the same outcome is not such a distinction" "$rubric"
    pin "carrying the competing approach into the canonical issue as an open decision" "$rubric"
    pin "Keep an outcome contested by an unresolved \`contradiction\` as an open decision that names the other issue" "$rubric"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear backlog refine closes readiness gaps from evidence before asking a person" {
  local skill="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/SKILL.md"
  local rubric="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/references/refinement-rubric.md"
  local report="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/references/full-backlog-report.md"

  assert_text_order "$skill" '**Search for conflicts.**' '**Close readiness gaps.**'
  assert_text_order "$skill" '**Close readiness gaps.**' 'Repeat Step 8 for any issue whose new evidence adds or changes a surface, outcome, requirement, or decision.'
  assert_text_order "$skill" 'Repeat Step 8 for any issue whose new evidence adds or changes a surface, outcome, requirement, or decision.' '**Propose one action per issue.**'
  assert_required_text "$skill" 'Compare it against the entire collected set, including other batches, and update the conflict register and affected grades before choosing actions.'
  assert_required_text "$skill" 'try to close it from evidence before concluding that a person must'
  assert_required_text "$skill" 'An item needs a person only after its sources were checked.'
  assert_required_text "$skill" 'Evidence closes an item; a plausible guess does not.'
  assert_required_text "$skill" 'Reconsider each `human-only` grade first.'
  assert_required_text "$rubric" '## Closing Gaps'
  assert_required_text "$rubric" 'A pattern that is only common in the code is context, not a decision.'
  assert_required_text "$rubric" 'Never turn unknown evidence into a question for a person.'
  assert_required_text "$rubric" 'Offer the options; never pick one.'
  assert_required_text "$rubric" 'A question decides the problem or outcome when its options lead to different problem statements or outcomes'
  assert_required_text "$report" 'Close readiness gaps one batch at a time after conflict review.'
  assert_required_text "$report" 'repeat conflict comparisons across batches for issues whose new evidence changes the inputs to the search'
}

@test "Linear backlog refine rewrites around an open question and accounts for what stays unready" {
  local skill="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/SKILL.md"
  local rubric="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/references/refinement-rubric.md"

  assert_required_text "$skill" 'Propose it whenever evidence closes at least one item, unless an open question decides the problem or outcome itself'
  assert_required_text "$skill" 'carry it in the draft as an open decision'
  assert_required_text "$skill" 'either Step 9 closed nothing or the answer decides the problem or outcome itself'
  assert_required_text "$skill" 'only when no item could be closed and every open item is still unknown'
  assert_required_text "$skill" 'Needs refinement after the drafts: {s} | waiting on a conflict decision {k} | on an answer {q} | on evidence this run could not reach {e}'
  assert_required_text "$rubric" 'with at least one item closed from evidence | `rewrite`'
  assert_required_text "$rubric" 'with no item closed and every open item still unknown | `keep`'
  assert_required_text "$rubric" 'An open decision keeps the issue `needs-refinement`.'
  assert_text_order "$rubric" 'An answer from a person decides the problem or outcome, at any clarity or scope | `ask`' '`scope = oversized` | `split`'
  assert_text_order "$rubric" '`freshness = stale` with no value signal | `ask` about relevance' 'with no item closed and every open item still unknown | `keep`'
}

@test "Linear backlog refine folds answers given in the session into drafts, not into Linear" {
  local skill="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/SKILL.md"
  local report="$BATS_TEST_DIRNAME/../skills/linear:backlog-refine/references/full-backlog-report.md"

  assert_required_text "$skill" 'as a decision already made, with who answered and the date'
  assert_required_text "$skill" 'for each ask, rewrite, or split child that carries a question'
  assert_required_text "$skill" "Fold an answer for a child draft key into the parent's split proposal"
  assert_required_text "$skill" 'The answer lifts the conflict-wide `ask` for draft generation.'
  assert_required_text "$skill" 'Keep the conflict and affected issues flagged in the current Linear grades and implementation handoff until read-back verifies'
  assert_required_text "$skill" 'An answer reaches Linear only through a batch approved under `--apply`'
  assert_required_text "$skill" '`keep` and `ask` never write.'
  assert_required_text "$report" 'When an answer revises a proposal, replace the affected rows, drafts, evidence, and questions in the batch files.'
  assert_required_text "$report" 'Read back the revised records and reconcile them before reporting updated totals or building an affected approval batch.'
  assert_required_text "$report" 'get fresh confirmation for any changed proposal.'
}
