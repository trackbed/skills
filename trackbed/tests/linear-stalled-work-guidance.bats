#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
}

@test "stalled work is a read-only, model-invocable report that needs Linear and gh" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" "name: linear:stalled-work"
  assert_required_text "$skill" 'argument-hint: "[team] [--days <n>] [--mine]"'
  assert_required_text "$skill" "disable-model-invocation: false"
  assert_required_text "$skill" "A run never moves, assigns, labels, or comments on an issue, and never comments on, re-runs, updates, merges, or closes a PR."
  assert_required_text "$skill" "what they ask for after reading the report is a new request"
  assert_required_text "$skill" 'MISSING REQUIREMENT: Linear MCP is required to find stalled work'
  assert_required_text "$skill" 'MISSING REQUIREMENT: an authenticated gh is required to check Pull Requests'
  assert_required_text "$skill" "Reply in the conversation and write no file."
  assert_required_text "$skill" "without running it"
}

@test "stalled work takes the time from the shell and defaults to seven days" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" "Take the time from the shell, never from memory, and give it in UTC."
  assert_required_text "$skill" 'Run `date -u +%Y-%m-%dT%H:%M:%SZ` and keep the output as `checkedAt`.'
  assert_required_text "$skill" 'The **cutoff** is `checkedAt` minus `--days` days, written in the same form.'
  assert_required_text "$skill" "A whole number of at least 1; the default is 7."
  assert_required_text "$skill" 'Reject an unknown flag, a repeated flag, or a `--days` value that is not a whole number of at least 1'
}

@test "stalled work scopes issues by leaving the backlog, not by a state name" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" 'An issue has **left the backlog** when its state type is `started`, or `unstarted` with a name that does not imply triage, backlog, or icebox.'
  assert_required_text "$skill" "Backlog, triage, completed, canceled, and duplicate states are out of scope."
  assert_required_text "$skill" "Follow every cursor"
  assert_required_text "$skill" 'The **candidates** are the issues in scope whose `updatedAt` is before the cutoff.'
  assert_required_text "$skill" 'The issue **left the backlog** at the `endedAt` of its latest entry in a state that Step 2 puts out of scope.'
}

@test "stalled work checks comments, sub-issues, PRs, and blockers before a verdict" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" "Report an issue as stalled only after its comments, sub-issues, and PRs were checked."
  assert_required_text "$skill" "keep the issue, say what is unknown, and call it possibly stalled"
  assert_required_text "$skill" '`parentId` set to the issue, `orderBy: "updatedAt"`, and `limit: 1`'
  assert_required_text "$skill" 'so `ABC-12` never matches `ABC-123`'
  assert_required_text "$skill" "A blocker counts only while it is not completed or canceled."
  assert_required_text "$skill" "The issue's **last activity** is the latest of its \`updatedAt\`, its newest comment, the latest sub-issue update, and each PR’s \`updatedAt\`"
  assert_required_text "$skill" "Drop the candidate when its last activity is at or after the cutoff from Step 1."
}

@test "stalled work combines branch and title matches with existing attachments" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" "gh api --paginate 'repos/{owner}/{repo}/pulls?state=all&per_page=100'"
  assert_required_text "$skill" '.html_url, .title, .head.ref, .state, .updated_at, .user.login'
  assert_required_text "$skill" 'even when the title omits the key'
  assert_required_text "$skill" 'combine every GitHub PR attached to the issue with every repository PR'
  assert_required_text "$skill" 'Deduplicate by URL before checking activity'
  assert_required_text "$skill" 'If pagination fails'
  assert_required_text "$skill" 'gh pr view <url> --json state,mergedAt'
}

@test "stalled work keeps additional PRs and every PR of a blocked issue" {
  local skill="skills/linear:stalled-work/SKILL.md"

  assert_required_text "$skill" 'keep every open PR whose `updated_at` is before the cutoff'
  assert_required_text "$skill" 'Under `--mine`, keep only PRs whose author login matches yours'
  assert_required_text "$skill" "and not when a check finishes"
  assert_required_text "$skill" "Omit a PR from the separate table only when the issue row gives that PR's cause and next step."
  assert_required_text "$skill" "Keep every other stalled PR there, including all stalled PRs of a blocked issue."
  assert_required_text "$skill" 'match `[A-Za-z][A-Za-z0-9]*-[0-9]+` as a whole token in the title or at the start of a branch-name segment'
  assert_required_text "$skill" '`ana/b2b-42-cache` points to `B2B-42`'
  assert_required_text "$skill" "A key Linear does not know is not an issue."
  assert_required_text "$skill" 'so an old PR often reads `UNKNOWN` the first time'
  assert_required_text "$skill" 'repeat its `gh pr view` a few seconds later'
  assert_required_text "$skill" 'An exit with `no checks reported` means none ran on the head commit, which is not a failure.'
}

@test "stalled work names causes from its reference and fails closed without it" {
  local skill="skills/linear:stalled-work/SKILL.md"
  local causes="skills/linear:stalled-work/references/stall-causes.md"

  assert_required_text "$skill" 'Read `references/stall-causes.md` and give every stalled issue and every stalled PR the first cause that matches'
  assert_required_text "$skill" "If the file cannot be read, stop and report the missing path; do not name causes from memory."
  assert_required_text "$causes" "Give each stalled item the first cause that matches, reading its table top to bottom."
  assert_required_text "$causes" "a command only helps the person who can run it"
  assert_required_text "$causes" "A bot that authored a PR cannot act on it"
  assert_required_text "$causes" '`gh` leaves out a team or code-owner request this login cannot see'
  assert_required_text "$causes" "The comment explains the stall; the table still decides the cause."
}

@test "stalled issue causes apply in a fixed order" {
  local causes="skills/linear:stalled-work/references/stall-causes.md"

  assert_text_order "$causes" "| 1 | Blocked |" "| 2 | PR stuck |"
  assert_text_order "$causes" "| 2 | PR stuck |" "| 3 | Merged, not closed |"
  assert_text_order "$causes" "| 3 | Merged, not closed |" "| 4 | PR closed unmerged |"
  assert_text_order "$causes" "| 4 | PR closed unmerged |" "| 5 | Started, no PR |"
  assert_text_order "$causes" "| 5 | Started, no PR |" "| 6 | Queued, not started |"
  assert_required_text "$causes" "A blocker that is completed or canceled does not block."
}

@test "open PR causes apply in a fixed order and name only existing commands" {
  local causes="skills/linear:stalled-work/references/stall-causes.md"

  assert_text_order "$causes" "| 1 | Draft |" "| 2 | Conflicts |"
  assert_text_order "$causes" "| 2 | Conflicts |" "| 3 | CI failing |"
  assert_text_order "$causes" "| 3 | CI failing |" "| 4 | Changes requested |"
  assert_text_order "$causes" "| 4 | Changes requested |" "| 5 | Check pending |"
  assert_required_text "$causes" "Name the pending check and ask its owner to inspect the latest run."
  assert_text_order "$causes" "| 5 | Check pending |" "| 6 | Awaiting review |"
  assert_text_order "$causes" "| 6 | Awaiting review |" "| 7 | Ready, not merged |"
  assert_required_text "$causes" 'Skip row 2 for a PR whose `mergeable` still reads `UNKNOWN` after the second read'

  local name
  for name in linear:issue-to-pr pr:shape-up pr:github-review-reply pr:github-review pr:review-queue; do
    assert_required_text "$causes" "/trackbed:$name"
    [ -f "skills/$name/SKILL.md" ] || {
      echo "stall-causes.md names /trackbed:$name, which is not a shipped skill"
      false
    }
  done
}

@test "stalled work reports issues and PRs in fixed columns" {
  local skill="skills/linear:stalled-work/SKILL.md"
  local column

  for column in Issue State Owner "Left backlog" "Last activity" "Why it is stuck" "Next step" PR Author "Linear issue" Opened; do
    # The formatter pads short tables, so match the cell without its closing pipe.
    assert_required_text "$skill" "| \`$column\`"
  done
  assert_required_text "$skill" 'Write "none since it left the backlog" when nothing happened after that day.'
  assert_required_text "$skill" "Bold the issue of each row where the next move is the user's."
  assert_required_text "$skill" "Leave out a table that has no rows, and the notes when there are none."
  assert_required_text "$skill" "When nothing is stalled, say so with the number of issues and PRs checked, add any notes, and stop."
}
