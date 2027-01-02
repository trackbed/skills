#!/usr/bin/env bats

load 'test_helper/common'

@test "code review modes and consumers require execution evidence" {
  local root="$BATS_TEST_DIRNAME/.."
  local skill="$root/skills/pr:code-review"
  run node --test "$root/tests/node/review-completion-eval.test.js"
  [ "$status" -eq 0 ]
  [[ "$(cat "$skill/SKILL.md")" == *'references/execution-contract.md'* ]] || false
  [[ "$(cat "$skill/references/team-mode.md")" == *'seal the exact temporary'* ]] || false
  [[ "$(cat "$skill/references/closeout-loop.md")" == *'Missing, incomplete, filtered-to-a-different-scope, or stale evidence blocks this loop'* ]] || false
  [[ "$(cat "$skill/references/output-template.md")" != *'Coverage Status (omit when complete)'* ]] || false
  [[ "$(cat "$(review_convergence_policy)")" == *'--report <saved-report> --aspects all'* ]] || false
}

@test "standard and team reviews use the Cloud requirements reviewer and disclose coverage through convergence" {
  local root="$BATS_TEST_DIRNAME/.."
  local skill="$root/skills/pr:code-review"
  local contract="$skill/references/execution-contract.md"
  local gate
  gate="$(review_convergence_policy)"
  for file in "$skill/SKILL.md" "$skill/references/team-mode.md"; do
    assert_required_text "$file" 'coverage.security.reviewers'
    assert_required_text "$file" 'requirements-reviewer'
  done
  assert_required_text "$root/agents/security-reviewer.md" 'In Conductor Cloud (CONDUCTOR_IS_LOCAL=0), select trackbed:requirements-reviewer'
  assert_required_text "$root/agents/code-reviewer.md" 'CONDUCTOR_IS_LOCAL=0'
  assert_required_text "$root/agents/requirements-reviewer.md" 'Do not perform or delegate vulnerability discovery'
  assert_required_text "$contract" 'Security aspect: documented requirements only (Conductor Cloud). No security assessment performed.'
  assert_required_text "$skill/references/output-template.md" 'requirements-reviewer'
  assert_required_text "$skill/references/review-discipline.md" 'trackbed:requirements-reviewer'
  assert_required_text "$gate" 'Pass the frozen `{work-requirements}`'
  assert_required_text "$gate" 'accept that completed Conductor Cloud review in full'
}

@test "execution helper rejects malformed commands without completing review" {
  run node "$BATS_TEST_DIRNAME/../skills/pr:code-review/scripts/review-execution.js" check
  [ "$status" -ne 0 ]
  [[ "$output" == *'INCOMPLETE:'* ]] || false
}

@test "review modes freeze no-cleanup without narrowing default aspect scope" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:code-review"
  local contract
  contract="$(cat "$skill/references/execution-contract.md")"
  [[ "$(cat "$skill/SKILL.md")" == *'Save this boolean as `noCleanup` in the execution plan while retaining `["all"]`'* ]] || false
  [[ "$(cat "$skill/references/team-mode.md")" == *'as `noCleanup` and `emphasizedDimensions` per `references/execution-contract.md`'* ]] || false
  [[ "$contract" == *'"noCleanup": false'* ]] || false
  [[ "$contract" == *'"emphasizedDimensions": []'* ]] || false
  [[ "$contract" == *'retain `aspects: ["all"]` for default scope'* ]] || false
  [[ "$contract" == *'still evaluates `removal` independently'* ]] || false
  [[ "$contract" == *'including convergence delta reviews with `noCleanup: true`'* ]] || false
}

@test "standard and team reviews require diff evidence even for explicit removal requests" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:code-review"
  local file
  for file in "$skill/SKILL.md" "$skill/references/team-mode.md"; do
    assert_text_count "$file" 'is active only if code was deleted, deprecated, consolidated, or refactored enough that safe removal needs verification.' 1 '`removal`'
  done
}

@test "code review resumes only an interrupted, unsealed, fresh run" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:code-review"
  local contract
  contract="$(cat "$skill/references/execution-contract.md")"
  [[ "$(cat "$skill/SKILL.md")" == *'${CLAUDE_PLUGIN_ROOT}/shared/agents/references/resumable-fanout.md'* ]] || false
  [[ "$(cat "$skill/SKILL.md")" == *'first check for a resumable run under `Resume an interrupted run`'* ]] || false
  [[ "$(cat "$skill/SKILL.md")" == *'record each reviewer in the execution ledger as soon as its result arrives'* ]] || false
  [[ "$contract" == *'## Resume an interrupted run'* ]] || false
  [[ "$contract" == *'mktemp -d "${TMPDIR:-/tmp}/trackbed-code-review.XXXXXX"'* ]] || false
  [[ "$contract" == *'review-execution.js" status "$CANDIDATE_RUN"'* ]] || false
  [[ "$contract" == *'Only after a match, read `references/resume-run.md`'* ]] || false
  local recovery
  recovery="$(cat "$skill/references/resume-run.md")"
  [[ "$recovery" == *'review-execution.js" requeue "$REVIEW_RUN"'* ]] || false
  [[ "$contract" == *'interrupts running jobs without failing them, so never record those jobs as `failed`'* ]] || false
  [[ "$contract" == *'and no `failed` job'* ]] || false
  [[ "$contract" == *'Team Mode and closeout-loop reruns skip this section and always `init` a fresh run'* ]] || false
  [[ "$recovery" == *'Review resumed: <M> of <N> agent results reused from run <run-id>'* ]] || false
  [[ "$contract" == *'A job the host cut off without a result has not failed'* ]] || false
}

@test "review level comes from the helper, is disclosed, and callers keep the full set" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:code-review"
  run node --test --test-name-pattern '^(each level|a level never|a ledger without)' "$BATS_TEST_DIRNAME/node/review-level.test.js"
  [ "$status" -eq 0 ]
  assert_concepts "$skill/SKILL.md" "Comprehensive PR Review" "only the review level the helper records may leave out" "never leave one out because the change looks small"
  assert_concepts "$skill/SKILL.md" "Review Workflow:" "raises the review level and never lowers it" "\`all\` is passed as an aspect" "in Team Mode"
  assert_concepts "$skill/references/execution-contract.md" "Review level" "model never chooses it" "can lower it"
  assert_concepts "$skill/references/execution-contract.md" "Review level" "\`levelDisclosure\`" "copy it unchanged" "directly under \`# PR Review Summary\`"
  assert_concepts "$skill/references/execution-contract.md" "Review level" "below \`full\`" "not a full review"
  assert_concepts "$skill/references/team-mode.md" "Step 1: Determine Review Scope" "save \`depth\` as \`full\`"
  assert_concepts "$skill/references/closeout-loop.md" "Workflow" "pass that level as \`--depth\`" "never lowers the level"
  assert_concepts "$BATS_TEST_DIRNAME/../skills/pr:github-review/SKILL.md" "Step 6: Run the Reviews" "--no-diff-comments --depth full"
  assert_concepts "$(review_convergence_policy)" "Gate 1: Regular Code Review" "\`--depth full\` to every"
}

@test "execution helper usage lists the status and requeue commands" {
  run node "$BATS_TEST_DIRNAME/../skills/pr:code-review/scripts/review-execution.js" status
  [ "$status" -ne 0 ]
  [[ "$output" == *'init|start|finish|record|sort|filter|requeue|status|seal|check'* ]] || false
}

@test "SQLite review evidence is available through the execution helper" {
  run node --test --test-name-pattern 'status can read exact committed output' "$BATS_TEST_DIRNAME/node/review-execution.test.js"
  [ "$status" -eq 0 ]
  [[ "$output" == *'status can read exact committed output and rejects tampered output'* ]] || false
}

@test "review producers and convergence use the same invocation counts and coverage disclosure" {
  local references="$BATS_TEST_DIRNAME/../skills/pr:code-review/references"
  local gate
  gate="$(review_convergence_policy)"
  assert_required_text "$references/execution-contract.md" '--agent-id "$RETURNED_AGENT_ID"'
  assert_required_text "$references/resume-run.md" 'resume "$REVIEW_RUN" --plan "$REVIEW_PLAN" --base "$BASE_REF"'
  assert_required_text "$references/execution-contract.md" 'receipt.lines'
  assert_required_text "$references/output-template.md" 'Filter disposition:'
  assert_required_text "$gate" '--launched "$LAUNCHED"'
  assert_required_text "$gate" '--reused "$REUSED"'
  assert_required_text "$gate" 'Review coverage:'
}
