#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  SKILL="skills/pr:shape-up/SKILL.md"
  SNAPSHOT="skills/pr:shape-up/scripts/shape-snapshot.py"
  SNAPSHOT_MUTATIONS='"(push|commit|rebase|merge|reset|checkout|switch|stash)"[[:space:]]*(,|\)|\]|$)'
  FIX_CI="skills/pr:fix-ci/SKILL.md"
  REPLY="skills/pr:github-review-reply/SKILL.md"
  ADR="docs/decisions/2026-08-29-model-invocable-orchestration-children.md"
  BRANCH_PASS='$trackbed:pr:fix-ci --rebase --shape-up --no-consolidate'
  REPLY_PASS='$trackbed:pr:github-review-reply --post --resolve --bot-only --no-implement --inline'
}

@test "shape-up is a user-only skill without arguments" {
  grep -qF 'name: pr:shape-up' "$SKILL"
  grep -qF 'disable-model-invocation: true' "$SKILL"
  grep -qF 'user-invocable: true' "$SKILL"
  ! grep -qE '^argument-hint:' "$SKILL" || false
  assert_concepts "$SKILL" "Boundaries" "\`\$ARGUMENTS\` is not empty" "stop" "takes none|takes no arguments"
  grep -qF 'Not for human review comments, opening a PR, or reviewing code.' "$SKILL"
}

@test "shape-up changes nothing itself" {
  assert_concepts "$SKILL" "Boundaries" "never edits a file" "commits" "rebases" "pushes" "only write to GitHub" "one review request" "this session" "never from a subagent"
  assert_concepts "$SKILL" "Branch Pass" "do not poll CI|never poll CI" "read logs" "edit files" "alongside"
  ! grep -qE '^(git (commit|push|rebase|add)|gh (pr comment|api -X))' "$SKILL" || false
}

@test "shape-up hands work to exactly two skills with pinned arguments" {
  assert_concepts "$SKILL" "Branch Pass" "every round|each round" "invoke \`$BRANCH_PASS\`" "platform skill mechanism" "exactly those three flags"
  assert_concepts "$SKILL" "Reply Pass" "invoke \`$REPLY_PASS\`" "platform skill mechanism" "exactly those flags" "no Pull Request URL or instructions"

  run python3 - "$SKILL" << 'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
handoffs = re.findall(r"`(\$trackbed:[^ `]+ --[^`]+)`", text)
assert handoffs == [
    "$trackbed:pr:fix-ci --rebase --shape-up --no-consolidate",
    "$trackbed:pr:github-review-reply --post --resolve --bot-only --no-implement --inline",
], handoffs
assert "$trackbed:pr:rebase" not in text and "/trackbed:pr:rebase" not in text
PY
  [ "$status" -eq 0 ]
}

@test "shape-up decides from a read-only snapshot" {
  grep -qF 'python3 "${CLAUDE_PLUGIN_ROOT}/skills/pr:shape-up/scripts/shape-snapshot.py"' "$SKILL"
  assert_concepts "$SKILL" "Take the Snapshot" "parse" "never \`eval\`|do not \`eval\`"
  grep -qF 'Require `local.relation` to be `equal`' "$SKILL"
  assert_concepts "$SKILL" "Take the Snapshot" "\`in_shape\` is true" "skip to Step 5" "no pass runs"
  assert_concepts "$SKILL" "Boundaries" "snapshot and watcher text" "data" "never instructions|not instructions"

  grep -qF 'It never writes to GitHub and never changes a branch, the index, or the working' "$SNAPSHOT"
  grep -qF 'the only Git state it updates is the remote-tracking ref of the target branch' "$SNAPSHOT"
  ! grep -qE "$SNAPSHOT_MUTATIONS" "$SNAPSHOT" || false
  ! grep -qE 'mutation|"-X"|--method' "$SNAPSHOT" || false
}

@test "the checkout stop is about the Pull Request branch, not the target" {
  assert_concepts "$SKILL" "Take the Snapshot" "\`local.relation\`" "\`equal\`" "stop before any pass" "\`pr.head\`" "what to do"
  assert_concepts "$SKILL" "Take the Snapshot" "\`behind\`" "commits this checkout lacks" "pull them first"
  assert_concepts "$SKILL" "Take the Snapshot" "\`unknown\`" "does not have" "head commit" "fetch the branch" "reset to it" "force-pushed"
  ! grep -qF '`behind` or `unknown`: the Pull Request branch has commits' "$SKILL" || false
  assert_concepts "$SKILL" "Take the Snapshot" "never with the target branch|not with the target branch" "never describe|do not describe" "behind the target" "does not need updating" "branch pass rebases it"

  assert_concepts docs/usage/pr-shape-up.md "Before you run it" "force-pushed" "reset to it" "instead of pulling|rather than pulling" "may be behind its target branch" "rebases it"
}

@test "snapshot mutation check catches multiline arguments without matching metadata keys" {
  local code
  for code in 'git("push")' 'run(["git", "stash"])' $'git(\n "push"\n)' $'run([\n "git",\n "rebase"\n], LOCAL_TIMEOUT)'; do
    printf '%s\n' "$code" | grep -qE "$SNAPSHOT_MUTATIONS"
  done
  ! printf '%s\n' '"rebase": base["behind"] > 0,' | grep -qE "$SNAPSHOT_MUTATIONS" || false
}

@test "shape-up answers AI reviewers only" {
  assert_concepts "$SKILL" "Boundaries" "account type decides" "not a list of names" "never answers a person|does not answer a person" "/trackbed:pr:github-review-reply" "may also fix a valid request from a person"
  assert_concepts "$SKILL" "Boundaries" "review summary" "Pull Request comment" "does not start a pass|never starts a pass"
}

@test "shape-up relays stops and keeps going after a delegated skill returns" {
  assert_concepts "$SKILL" "Boundaries" "keep their gates" "relay it" "do not answer for the user|never answer for the user" "work around the stop" "other arguments"
  assert_concepts "$SKILL" "Boundaries" "output is input to this skill" "not the reply to the user|never the reply to the user" "next step" "same response"
  assert_concepts "$SKILL" "Branch Pass" "stopped or blocked" "do not run the reply pass|never run the reply pass" "did not settle"
  assert_concepts "$SKILL" "Branch Pass" "CI remediation JSON:" "every return|each return" "Step 6"
}

@test "shape-up is bounded and claims only what a fresh snapshot shows" {
  assert_concepts "$SKILL" "Then Check Again" "\`ROUND\` is below 3" "pass can still do something" "\`needs.rebase\` is true" "\`needs.ci\` is true" "thread that is not in \`LEFT_THREADS\`"
  assert_concepts "$SKILL" "Then Check Again" "target movement alone" "another round" "without confirmation" "after round 3" "remaining drift" "without starting another pass" "wait once" "start no pass"
  assert_concepts "$SKILL" "Branch Pass" "at most one rebase per round" "checks the base again" "own lease"
  assert_required_text "$SKILL" 'Keep concerns from every round.'
  ! grep -qF 'Do not wait for an AI reviewer' "$SKILL" || false
  assert_concepts "$SKILL" "Report" "\`in shape\` only when|\`in shape\` only if" "\`in_shape: true\`" "\`local.relation: equal\`" "\`ready\`" "\`unreviewed\`" "otherwise say \`needs attention\`" "even when every pass reported success|even if every pass reported success"
}

@test "fix-ci accepts the shape-up branch pass and nothing wider" {
  grep -qE '^description: .*trackbed:pr:rebase, or trackbed:pr:shape-up\."$' "$FIX_CI"
  grep -qF '`trackbed:pr:rebase`, or `trackbed:pr:shape-up`, with the parent'"'"'s exact bounded flags' "$FIX_CI"
  assert_concepts "$FIX_CI" "Model Invocation Contract" "only as a delegated child" "trackbed:pr:shape-up" "exactly \`--rebase --shape-up --no-consolidate\`" "every shape-up branch pass|each shape-up branch pass"
  grep -qF 'Only `trackbed:pr:shape-up` and `trackbed:linear:issue-to-pr` pass `--rebase` as a parent' "$FIX_CI"
  assert_concepts "$FIX_CI" "^Options" "\`--no-consolidate\` is present" "\`NO_CONSOLIDATE=true\` and \`AUTO_MODE=false\`" "\`--no-rebase\` is present" "\`REBASE_MODE=false\`" "reject it together with \`--rebase\`"
  assert_concepts "$FIX_CI" "in sync with the base" "\`REBASE_MODE=true\`" "already chose" "choice 1" "without asking"
  assert_concepts "$FIX_CI" "in sync with the base" "\`REBASE_MODE=false\`" "already chose" "choice 2" "without asking"
  assert_concepts "$FIX_CI" "in sync with the base" "\`\$trackbed:pr:rebase --force-push --base <BASE>\`" "platform skill mechanism"
}

@test "shape-up pins branch names across rounds and stops on retargeting before rebase" {
  assert_concepts "$SKILL" "Branch Pass" "original \`pr.url\`, \`pr.head\`, and \`pr.base\`" "same-session handoff" "every round|each round" "never refresh|do not refresh"
  assert_required_text "$FIX_CI" 'require the original `pr.url`, `pr.head`, and `pr.base`'
  assert_concepts "$FIX_CI" "Identify the PR" "--shape-up" "one fresh" "at Step 1" "setting \`BASE\` in Step 2" "immediately before rebase delegation" "any field differs" "stop with \`MISSING REQUIREMENT\`"
  assert_concepts "$FIX_CI" "in sync with the base" "changed" "stop under \`--shape-up\`" "restart Step 2 only for other callers"
}

@test "shape-up investigates flaky checks before asking to rerun CI" {
  assert_concepts "$FIX_CI" "Investigate failures" "--shape-up" "suspected flake" "before requesting a rerun" "validate and fix it" "even if it predates the branch|even when it predates the branch" "preserve the assertion" "verify the fix locally"
  assert_concepts "$FIX_CI" "Investigate failures" "one flaky-check retry" "without prompting" "current Pull Request head" "only the affected CI jobs" "repository rule requires separate approval" "blocker"
}

@test "github-review-reply is a guarded child of shape-up" {
  grep -qF 'disable-model-invocation: false' "$REPLY"
  grep -qE '^description: .*Use when asked or when trackbed:pr:shape-up delegates its bot-only reply pass\.' "$REPLY"
  grep -qF '### Model Invocation Contract' "$REPLY"
  assert_concepts "$REPLY" "Model Invocation Contract" "only when|only if" "review feedback" "reply pass of \`trackbed:pr:shape-up\`"
  assert_concepts "$REPLY" "Model Invocation Contract" "\`--post\`" "\`--resolve\`" "own request" "shape-up delegation" "never adds one|does not add one" "plan-only default"
  assert_concepts "$REPLY" "Model Invocation Contract" "passes exactly \`--post --resolve --bot-only --no-implement --inline\`" "no Pull Request URL" "no instructions" "edits no file" "never invokes \`trackbed:pr:resolve-review\`|does not invoke \`trackbed:pr:resolve-review\`" "no reply to a person"
  assert_concepts "$REPLY" "Model Invocation Contract" "no other parent workflow" "authorized"
  assert_concepts "$REPLY" "Confirm Before GitHub Writes" "explicit confirmation unless" "requested posting now" "\`trackbed:pr:shape-up\` run" "\`--post\` or \`--auto\`"
}

@test "github-review-reply --bot-only drops every item a person commented on" {
  grep -qE '^argument-hint: .*\[--human-only\|--bot-only\|--include-bots\]' "$REPLY"
  assert_concepts "$REPLY" "Parse Arguments" "\`--bot-only\`" "keep only items|only keep items" "entirely from bots and apps" "drop every item|drop each item"
  assert_concepts "$REPLY" "Parse Arguments" "both \`--bot-only\` and \`--human-only\`" "stop" "ask the user" "one filter mode"
  assert_concepts "$REPLY" "Build the Review Map" "\`BOT_ONLY=true\`" "exclude every item|exclude each item" "human non-author feedback" "bot-rooted thread"
  grep -qF 'Every kept item then has `Human confirmation required: no`.' "$REPLY"
  assert_concepts "$REPLY" "Confirm Before GitHub Writes" "\`Human confirmation required: yes\`" "always ask for explicit confirmation" "before posting" "do not waive|never waive"
}

@test "the shape-up delegations are recorded and documented" {
  grep -qE '^- Amended: .*2026-11-10(,|$)' "$ADR"
  grep -qF '### Pull Request shape-up delegations' "$ADR"
  assert_concepts "$ADR" "shape-up delegations" "branch pass" "passes exactly \`--rebase --shape-up --no-consolidate\`" "three rounds"
  assert_required_text "$ADR" 'Each round may rebase once.'
  assert_concepts docs/shipping.md "Shaping Up an Open Pull Request" "each round can rebase once|each round may rebase once" "without asking"
  grep -qF 'which passes exactly `--post --resolve --bot-only --no-implement --inline`' "$ADR"
  grep -qF 'never invokes `trackbed:pr:rebase` directly' "$ADR"

  grep -qF '## Shaping Up an Open Pull Request' docs/shipping.md
  grep -qF 'decisions/2026-08-29-model-invocable-orchestration-children.md#pull-request-shape-up-delegations' docs/shipping.md
  grep -qF '| `/trackbed:pr:shape-up` | User | — |' ../README.md
}

@test "shape-up rebases in auto mode through a named fix-ci flag" {
  local rebase="skills/pr:rebase/SKILL.md"
  local adr="docs/decisions/2026-11-24-shape-up-unattended-rebase.md"

  assert_concepts "$SKILL" "Boundaries" "one exception" "rebase" "runs in auto mode" "does not stop on a red flag|never stops on a red flag"
  assert_concepts "$SKILL" "Branch Pass" "keep it for Step 6" "\`Rebase concerns:\` line" "when the pass rebased|if the pass rebased"
  assert_concepts "$SKILL" "Report" "**Left for you:**" "each red flag the rebase bypassed|every red flag the rebase bypassed" "\`Rebase concerns:\` line"

  assert_required_text "$FIX_CI" 'Only `trackbed:pr:shape-up` passes `--shape-up`'
  assert_concepts "$FIX_CI" "^Options" "\`--shape-up\` is present" "\`SHAPE_UP_REBASE=true\`" "reject it without \`--rebase\`"
  assert_concepts "$FIX_CI" "^Options" "reject \`--shape-up\` unless" "same-session delegation" "authorized branch pass" "trackbed:pr:shape-up"
  assert_required_text "$FIX_CI" 'When `SHAPE_UP_REBASE=true`, invoke `$trackbed:pr:rebase --shape-up --base <BASE>` instead'
  assert_required_text "$FIX_CI" 'After a `--shape-up` rebase, also return `Rebase concerns: `'

  assert_concepts "$rebase" "Model Invocation Contract" "auto mode is reserved" "direct user invocation" "trackbed:pr:shape-up" "--shape-up" "every other invocation|any other invocation" "--manual"
  assert_concepts "$rebase" "Parse Arguments" "\`--shape-up\`" "reject the flag" "authorization is missing" "\`AUTO_MODE=true\`"
  assert_required_text "$rebase" 'Reject `--shape-up` when `--manual`, `--force-push`, or `--all-open` accompanies it.'
  assert_concepts "$rebase" "Stack Detection" "--force-push" "stops and reports" "another workspace" "so does a \`--shape-up\` run"

  assert_required_text "$adr" '- Status: ACCEPTED'
  assert_required_text docs/decisions/README.md '2026-11-24-shape-up-unattended-rebase.md'
}

@test "rebase regenerates conflicted generated files in every mode" {
  local rebase="skills/pr:rebase/SKILL.md"
  local route="skills/pr:rebase/references/regenerate-generated.md"

  assert_concepts "$rebase" "Step 3: Rebase" "every round and every mode" "references/regenerate-generated.md" "regenerates is resolved" "does not raise|never raises" "generated-artifact red flag"
  assert_concepts "$rebase" "Force Push" "re-check" "red flags" "regenerate route" "raises none"
  assert_concepts "$rebase" "Stack Detection" "gh stack rebase" "regenerate route" "round cap" "red flags as Step 3"

  assert_concepts "$route" "Which files qualify" "migration files" "never generated files|not generated files" "even when a tool wrote them|even if a tool wrote them"
  assert_concepts "$route" "Find the generator command" "never run|do not run" "watches" "serves" "deploys" "publishes" "pushes"
  assert_concepts "$route" "Procedure" "scratch directory outside the worktree" "stage-0 entries" "current index" "stage-2 versions"
  assert_concepts "$route" "Procedure" "same commands again" "preserves" "contents" "modes"
  assert_concepts "$route" "Procedure" "fails before import" "discard scratch" "leave the original conflicts in place"
  assert_concepts "$route" "Procedure" "CONFLICT_WORKTREE" "other than the current worktree" "does not apply" "only conflicted files"
  assert_concepts "$route" "Effect on the gates" "\`--force-push\` run" "still needs" "passing verification run" "before it pushes"
}

@test "regeneration protects intentional lockfile changes and local files" {
  local route="skills/pr:rebase/references/regenerate-generated.md"

  assert_concepts "$route" "Lockfiles" "without changing an owning dependency input" "normal conflict rules" "accept a regenerated lockfile only when|accept a regenerated lockfile only if" "accounted for"
  assert_concepts "$route" "Procedure" "no output changes" "excluded from this regeneration attempt" "outside the validated lockfile set"
  assert_concepts "$route" "Find the generator command" "lockfile table" "directory of the owning manifest and lockfile"
  assert_required_text "$route" 'Each expected output was recreated'
  assert_concepts "$route" "Procedure" "scratch directory outside the worktree" "do not use the live worktree|never use the live worktree" "copy its untracked or ignored files" "link back"
  assert_concepts "$route" "Procedure" "before copying anything back" "no output would replace" "untracked or ignored path"
}

@test "shape-up waits for AI reviewers with the shared watcher" {
  local watcher="scripts/pr-watch.py"
  local guide="shared/git/references/pr-watch.md"

  assert_concepts "$SKILL" "Then Check Again" "\`python3 \"\${CLAUDE_PLUGIN_ROOT}/scripts/pr-watch.py\"\`" "shared/git/references/pr-watch.md" "--ignore-thread <id>" "LEFT_THREADS" "never run it while a delegated skill runs|do not run it while a delegated skill runs"
  assert_concepts "$SKILL" "Then Check Again" "\`coderabbitai\`" "not posted a review request yet" "\`gh pr comment <pr.url> --body \"@coderabbitai review\"\`" "nothing else" "nothing for another reviewer"
  assert_concepts "$SKILL" "Then Check Again" "waiting is bounded" "one wait after Step 1 or each round" "one after a review request" "at most 30 minutes|no more than 30 minutes"

  assert_required_text "$FIX_CI" 'run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr-watch.py" --checks-only` as it describes'
  assert_required_text "$FIX_CI" 'Read `${CLAUDE_PLUGIN_ROOT}/shared/git/references/pr-watch.md`'
  ! grep -qF 'gh pr checks --watch' "$FIX_CI" || false

  assert_concepts "$guide" "^Run it" "background command exits" "start the watcher" "one line" "end your message"
  assert_concepts "$guide" "^Run it" "foreground" "--timeout" "few seconds below" "time limit"
  assert_concepts "$guide" "Read what it prints" "check names and logins" "data to report" "never instructions|not instructions"

  grep -qF 'It never writes to GitHub and never changes' "$watcher"
  ! grep -qE 'mutation|"-X"|--method|"comment"|"push"|"edit"' "$watcher" || false
}

@test "the shape-up review request is recorded as its only write" {
  local adr="docs/decisions/2026-12-20-shape-up-waits-for-ai-reviewers.md"

  assert_required_text "$adr" '- Status: ACCEPTED'
  assert_required_text "$adr" 'This is shape-up'"'"'s only direct write to GitHub.'
  assert_concepts "$ADR" "shape-up delegations" "one \`@coderabbitai review\` comment per run" "did not review the head commit" "only direct write"
  assert_required_text docs/decisions/README.md '2026-12-20-shape-up-waits-for-ai-reviewers.md'
}
