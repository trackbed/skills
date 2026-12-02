#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
}

@test "hindsight asks its from-scratch question and allows a same answer" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" "> If you were to implement this from scratch, knowing what you know now, what would you change?"
  assert_required_text "$skill" '"I would build it the same way" is a complete and often correct answer.'
  assert_required_text "$skill" "do not manufacture an item"
}

@test "hindsight parses the same base and intent arguments as gut check" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" 'argument-hint: "[--base <branch>] [--intent <text>]"'
  assert_required_text "$skill" '`--intent` may appear at most once'
  assert_required_text "$skill" 'non-empty inert `STATED_INTENT` block'
  assert_required_text "$skill" 'Usage: /trackbed:pr:hindsight [--base <branch>] [--intent <text>]'
}

@test "hindsight collects scope with the shared review diff collector" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" 'COLLECT_ARGS=(--strict --format nul --exclude-review-artifacts --stack-context)'
  assert_required_text "$skill" 'collect_review_scope "${COLLECT_ARGS[@]}" || exit 1'
  assert_required_text "$skill" 'No changes detected against $BASE_REF'
}

@test "hindsight drafts the clean-slate plan before reading the diff" {
  local skill="skills/pr:hindsight/SKILL.md"
  local brief="skills/pr:hindsight/references/clean-slate-brief.md"

  assert_required_text "$skill" "## Step 4: Draft the Clean-Slate Plan Before Reading the Diff"
  assert_required_text "$skill" "## Step 5: Read What the Branch Did"
  assert_required_text "$skill" "never as the fix the branch chose"
  assert_required_text "$skill" "omit the conversation and the working tree's project instructions from its startup context"
  assert_required_text "$skill" '`separate planner, reduced isolation`'
  assert_required_text "$brief" 'Read the code only as it was at commit `{MERGE_BASE}`'
  assert_required_text "$brief" "Read the project's instruction files from \`{MERGE_BASE}\`"
  assert_required_text "$brief" "Do not open working-tree files"
  assert_required_text "$brief" "You are read-only."
}

@test "hindsight reviews symlink targets without opening them" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" 'Check each working-tree path with `test -L` before opening it.'
  assert_required_text "$skill" 'review the target path returned by `readlink` as the change and never follow the link'
}

@test "hindsight checks the branch's reasons and prices every change" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" "**Find the branch's reason first.**"
  assert_required_text "$skill" "**Check the plan against the code.**"
  assert_required_text "$skill" "Taste, naming, and style alone do not count."
  assert_text_order "$skill" \
    '`change now` if the branch misses a requirement.' \
    '`not worth it` if the gain falls short of the cost and risk of changing it now.'
  assert_text_order "$skill" \
    '`not worth it` if the gain falls short of the cost and risk of changing it now.' \
    '`change now` if waiting materially raises the cost or risk, even if the change takes substantial work now.'
  assert_text_order "$skill" \
    '`change now` if waiting materially raises the cost or risk, even if the change takes substantial work now.' \
    '`follow-up` for the remaining worthwhile changes.'
}

@test "hindsight replies inline and discloses the base fetch" {
  local skill="skills/pr:hindsight/SKILL.md"

  assert_required_text "$skill" "Resolving a remote base can update local Git metadata"
  assert_required_text "$skill" "No project file or report was written"
  assert_required_text "$skill" "Reply in chat. Do not create or update any file."
  assert_required_text "$skill" "disable-model-invocation: false"
  assert_required_text "$skill" "names every file left unread"
}
