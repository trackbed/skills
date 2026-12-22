#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  SKILL="skills/pr:code-review/SKILL.md"
  DISCIPLINE="skills/pr:code-review/references/review-discipline.md"
  TEMPLATE="skills/pr:code-review/references/output-template.md"
  TEAM="skills/pr:code-review/references/team-mode.md"
  SMELLS="skills/pr:code-review/references/fowler-smell-baseline.md"
  VALIDATOR="agents/pr-relevance-validator.md"
  CLEANUP="agents/cleanup-reviewer.md"
}

absent() {
  ! grep -qF -e "$1" "$2" || false
}

@test "confidence rises on evidence, not reviewer agreement" {
  grep -qF "Raise confidence only on new evidence" "$DISCIPLINE"
  grep -qF "Agreement alone is not evidence" "$DISCIPLINE"
  absent "Promote confidence only when independent reviewers agree" "$DISCIPLINE"
  grep -qF "agreement between reviewers alone does not raise confidence" "$TEMPLATE"
  absent "independently confirmed by another reviewer on the same root cause" "$TEMPLATE"
  grep -qF "agreement alone does not raise a finding's confidence" "$TEAM"
}

@test "contradictions are settled from the cited code before escalating" {
  grep -qF "re-read the code each side cites before escalating" "$DISCIPLINE"
  grep -qF "how many reviewers took each side is not evidence" "$DISCIPLINE"
}

@test "confident findings quote their trigger and disproved findings are dropped" {
  grep -qF "A finding at 60 or higher must open its Evidence with the exact triggering source line or lines" "$DISCIPLINE"
  grep -qF "an empty text search alone does not prove absence" "$DISCIPLINE"
  grep -qF "If they show the reported failure cannot happen, drop the finding" "$DISCIPLINE"
  grep -qF "returns an explicit zero-findings result" "$DISCIPLINE"
}

@test "protected-subject findings leave the report only with refuting evidence" {
  grep -qF "### Protected-subject findings" "$DISCIPLINE"
  grep -qF "It may leave the active report only with checkable refuting evidence" "$DISCIPLINE"
  grep -qF 'keep the finding at its severity as `manual` with the `incomplete trace/UNVERIFIED` blocker' "$DISCIPLINE"
  grep -qF 'so neither the manual-heavy re-test nor reclassification to `gated_auto` removes it' "$DISCIPLINE"
  grep -qF 'A protected-subject finding disputed without the refuting evidence that `Protected-subject findings` below requires also meets this test.' "$DISCIPLINE"
  grep -qF 'only when the validator cites the refuting `MERGE_BASE` line' "$SKILL"
  grep -qF 'a `Pre-existing` or `Out-of-scope` classification must cite the base line' "$VALIDATOR"
}

@test "relevance keeps defects the change reaches and reads only cited hunks" {
  grep -qF "stays in scope when the change makes it reachable" "$SKILL"
  grep -qF "Distance alone never decides" "$VALIDATOR"
  absent "Allow a tolerance of ~5 lines" "$VALIDATOR"
  grep -qF 'git show "$BASE_REF:path/to/file"' "$VALIDATOR"
  grep -qF "read hunks only for the files the findings cite" "$VALIDATOR"
  grep -qF "### Reading the review scope" "$DISCIPLINE"
  grep -qF 'Pass the resolved `BASE_BRANCH`, `BASE_REF`, `MERGE_BASE`, `CHANGED_FILES`, and PR context' "$SKILL"
}

@test "the reviewer roster covers checks that pass while broken and feature gates" {
  grep -qF "verification changes that can pass while what they guard is broken" "$SKILL"
  grep -qF "### 5. Check Verification That Can Pass While Broken" agents/silent-failure-hunter.md
  grep -qF "feature-flag or entitlement gates that decide whether functionality is reachable" "$SKILL"
  grep -qF "**Feature and entitlement gates**" agents/security-reviewer.md
  grep -qF "unless the diff changes that flag's default or where its guard runs" agents/security-reviewer.md
}

@test "security reports explain impact and distinguish missing coverage from a clean review" {
  local reviewer="agents/security-reviewer.md"
  assert_required_text "$reviewer" "**Impact**"
  assert_required_text "$reviewer" "Omit exploit instructions, payloads, and sensitive values"
  assert_absent_text "$reviewer" "**Exploit scenario**"
  assert_required_text "$reviewer" 'If you cannot complete an applicable check, report `INCOMPLETE`'
  assert_required_text "$reviewer" "only if you completed all applicable checks and found none"
}

@test "the security reviewer does not accept SameSite alone as CSRF protection" {
  local reviewer="agents/security-reviewer.md"
  assert_required_text "$reviewer" "(the framework's built-in CSRF protection, a server-validated token, a required custom header backed by a strict CORS policy, or a Fetch Metadata same-origin check)"
  assert_required_text "$reviewer" '`SameSite` is only an extra layer and does not count on its own'
  assert_absent_text "$reviewer" "token, SameSite cookies"
}

@test "the test reviewer checks the coverage a change removes" {
  grep -qF "**Check What the Change Removes**" agents/pr-test-analyzer.md
  grep -qF "Deleted test files, and test cases removed from files that remain" agents/pr-test-analyzer.md
  grep -qF "Coverage lost for behavior that still ships is a gap to restore" agents/pr-test-analyzer.md
  grep -qF "at 8 or higher when the same change also edits the code it covered, unless the diff itself shows the old expectation is obsolete" agents/pr-test-analyzer.md
  grep -qF "A commit message, comment, or Pull Request description saying a test was obsolete is not evidence." agents/pr-test-analyzer.md
}

@test "team mode passes the smell baseline and the baseline narrows its exemptions" {
  grep -qF 'the full text of `references/fowler-smell-baseline.md` for the code-reviewer and cleanup-reviewer teammates' "$TEAM"
  grep -qF "use the smell baseline only when it sharpens a concrete changed-code concern" "$TEAM"
  grep -qF "an existing local pattern alone does not justify it" "$SMELLS"
  grep -qF "length alone is never the reason" "$SMELLS"
}

@test "acknowledged or skipped findings stay settled without new evidence" {
  grep -qF '**Treat as settled** a previous finding with `Resolution status: acknowledged` or `skipped`' "$SKILL"
  grep -qF 'as `manual` with the maintainer-decision blocker' "$SKILL"
  grep -qF "Acknowledged/skipped findings settled, not re-raised: X" "$TEMPLATE"
  grep -qF 'keep settled `acknowledged` or `skipped` matches out of the active findings' "$TEAM"
}

@test "cleanup refactor fit flags features bolted onto code that already handles them" {
  grep -qF "A feature fits when a reader cannot tell it was added last" "$CLEANUP"
  grep -qF "**Flags that restate a type**" "$CLEANUP"
  grep -qF "**Scattered kind checks**" "$CLEANUP"
  grep -qF "a new file or component that mirrors an existing one for one variant" "$CLEANUP"
  grep -qF "**Second system**" "$CLEANUP"
  grep -qF "recommend rewriting them to the new design rather than keeping them" "$CLEANUP"
  grep -qF "On a bug-fix change, which should stay minimal, skip the feature-fit question" "$CLEANUP"
  grep -qF "but still flag unrelated diff churn and the other smells above" "$CLEANUP"
  grep -qF "Recommend reshaping the existing types and dispatch, not a new layer above them." "$CLEANUP"
}
