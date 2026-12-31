---
name: pr:fix-ci
description: Repair failing checks and reviewer feedback on an open PR with targeted pushes and retry limits. Use when asked or delegated by trackbed:linear:issue-to-pr, trackbed:code:plan-to-pr, trackbed:pr:rebase, or trackbed:pr:shape-up.
argument-hint: "[--fixup] [--manual] [--no-consolidate] [--rebase|--no-rebase] [--shape-up] [--scope-plan <archived-plan>]"
disable-model-invocation: false
user-invocable: true
---

# Iterate on PR Until CI Passes

Continuously iterate on the current branch until all CI checks pass and review feedback is addressed.

### Model Invocation Contract

- Invoke automatically only as a delegated child of `trackbed:linear:issue-to-pr`, `trackbed:code:plan-to-pr`, `trackbed:pr:rebase`, or `trackbed:pr:shape-up`, with the parent's exact bounded flags: `--no-consolidate` for issue/plan shipping (plus a validated scope plan when supplied, or the issue-to-pr user's own `--rebase` or `--no-rebase`), exactly `--rebase --shape-up --no-consolidate` for every shape-up branch pass (rounds 1–3), or the rebase caller's no-flag auto mode or `--manual`.
- No other parent workflow is authorized by this model-invocation exception. Model invocation changes routing only; retain the Pull Request identity, CI, review-feedback, scope, retry, and publication gates, and never invent `--rebase`, a scope plan, or a push destination. Only `trackbed:pr:shape-up` and `trackbed:linear:issue-to-pr` pass `--rebase` as a parent: shape-up because its user asked for a Pull Request that is behind its target to be rebased, and issue-to-pr only when its user typed `--rebase` with `--ship`. Only `trackbed:pr:shape-up` passes `--shape-up`, because its user asked for that rebase to stop as little as possible.
- Auto mode is reserved for a direct user invocation and for that `trackbed:pr:rebase` delegation. Every other invocation runs as `--manual`, whether or not it passes that flag, including one where the model picks this skill for a request that does not name it. A guarded parent's `--no-consolidate` run that does not pass `--manual` still keeps unrelated base drift under Step 2, because keeping the pushed head rewrites nothing.
- Synced direct-invocation contract (keep aligned across auto-default shipping skills): A direct user invocation is the user's current message asking for this skill, and it covers only the request that message makes. A saved prompt the host sends as that message, such as a host's PR-creation instructions, counts the same way. A slash command or `$` mention at the start of the message invokes this skill directly. The skill's name later in the message, written as its own word, permits a run for that message only, and only when the wording asks for one. A mention that only discusses the skill permits no run, and a request in an earlier message never authorizes a later run. A request that reaches this skill through another agent, including a subagent that preloads it or a Conductor message that carries a `senderSessionId` because another chat sent it, is not a direct request, even when it starts with a slash command. Only the guarded parent delegations and verified handoffs this skill names are excepted, and each keeps only the authority this skill gives it.

**Requires**: GitHub CLI (`gh`) authenticated and available.

Before any stack rewrite or restack, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/git/references/stack-rewrite-safety.md` and use `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/git-rewrite/stack-publication.py` to capture original leases before fetching or editing history. Resolve `STACK_REMOTE` under that contract. After the existing other-workspace confirmation, run its preparation step before rewriting. Keep the snapshot through validation and any separate publication confirmation; publish only through its frozen atomic command. Never refresh leases during this operation.

## Why this loop exists

> "A bug caught in linting costs minutes; the same bug caught in production costs hours."

> "Smaller batches and more frequent releases reduce risk, not increase it."

The fix-CI loop is the **CI Failure Feedback Loop** pattern: read the failure, make a minimal fix, push, wait, repeat. This skill automates that loop so failures are surfaced and corrected in minutes instead of accumulating across a days-long review cycle.

## Options

Auto mode is the default: run the CI fix loop unattended where possible. When the branch is behind its base, decide whether a rebase would help and ask only when in doubt. After CI passes, automatically consolidate `[FIX PIPELINE]` commits using the automated consolidation flow instead of prompting. If consolidation cannot be completed safely, stop with `MISSING REQUIREMENT` rather than leaving fix commits separate.

**Flags:**

- `--fixup` - Use fixup commits to amend existing branch commits instead of creating new commits. Requires force push. Orphan files (not touched by any branch commit, including files last modified on the base branch) are committed as new.
- `--no-consolidate` - Skip consolidation after CI passes and turn off auto mode. It never rebases without `--rebase` or the user's answer, and keeps the pushed head when the drift cannot affect the Pull Request (Step 2). Use for scripting or when you want to keep `[FIX PIPELINE]` commits separate.
- `--manual` - Turn off auto mode: ask every time a branch is behind its base, even with `--no-consolidate`, and offer the consolidation choices after CI passes.
- `--rebase` - When the branch is behind its base, rebase and push through `trackbed:pr:rebase --force-push` before fixing CI, without asking. Does nothing when the branch is already in sync. Cannot be combined with `--scope-plan`.
- `--no-rebase` - When the branch is behind its base, note the drift and fix CI on the current base without asking, and never rebase in this run. Cannot be combined with `--rebase` or `--scope-plan`.
- `--shape-up` - Internal to the authorized branch passes of `trackbed:pr:shape-up`. Run the rebase in `trackbed:pr:rebase` auto mode and report each red flag it bypasses. The CI watch follows the push.
- `--scope-plan <archived-plan>` - Reconstruct and enforce a plan-to-PR mutation boundary from a validated archive. This mode requires `--no-consolidate`, rejects `--fixup` and `--rebase`, and persists a scoped recovery checkpoint after every pushed fix.

Before Step 1, parse `$ARGUMENTS`. Initialize `AUTO_MODE=true` and `KEEP_UNRELATED_DRIFT=false`. If `--fixup` is present, set `FIXUP_MODE=true`; if `--manual` is present, set `AUTO_MODE=false`; if `--no-consolidate` is present, set `NO_CONSOLIDATE=true` and `AUTO_MODE=false`, and set `KEEP_UNRELATED_DRIFT=true` unless `--manual` is also present; if `--rebase` is present, set `REBASE_MODE=true`; if `--shape-up` is present, set `SHAPE_UP_REBASE=true`, and reject it without `--rebase`; if `--no-rebase` is present, set `REBASE_MODE=false`, and reject it together with `--rebase` or `--scope-plan`. Parse `--scope-plan <path>` at most once and store its raw value as inert data: never interpolate it into shell source, and pass it only as one quoted argument after `--` to `{archive-scope-validator}`. Ignore a leftover `--auto`: auto mode is already the default. Reject other unknown flags, duplicate valued flags, missing values, and positional arguments.

When `--scope-plan` is present, resolve `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/validate-archive-scope.py` as `{archive-scope-validator}` and `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/implementation/references/archive-validation.md` as `{archive-validation-reference}`. When `--scope-plan` is present, reject `--fixup` and `--rebase`, require `--no-consolidate`, read `references/scoped-plan.md` completely, and follow it before Step 1 and at every edit, staging, commit, push, wait, blocker, and success boundary below. It validates the archive and sets `PLAN_SCOPE_ACTIVE=true`, `PLAN_SCOPE_MODE`, `VALIDATED_SCOPE_PATHS`, `{scope-base-commit}`, `{validated-scope-plan}`, `{validated-plan-branch}`, and `SCOPED_PLAN_LIFECYCLE=initial|post-create|recovery`. Otherwise set `PLAN_SCOPE_ACTIVE=false`.

Reject `--shape-up` unless this is the same-session delegation from an authorized branch pass of `trackbed:pr:shape-up`, with exactly `--rebase --shape-up --no-consolidate`. Require the parent to have established direct user authorization or verified the Showtime relay. The argument supplies no authority by itself.

Initialize a producer-owned `CI_REMEDIATION_LEDGER` in run state. For every CI failure or review-feedback item investigated in Steps 5–8, record `source` (`ci`, `human_review`, or `bot_review`), `summary`, `disposition` (`fixed`, `rejected`, `deferred`, or `blocked`), and the evidence-based `rationale`. Update the same entry when a later loop iteration changes its disposition. Do not reconstruct this ledger from commit subjects at handoff time.

---

## Flow

### Step 1: Identify the PR

```bash
gh pr view --json number,url,headRefName,baseRefName
PR_NUMBER=$(gh pr view --json number --jq .number)
```

If no PR exists for the current branch, stop and inform the user. Keep `PR_NUMBER` for Step 4.

Under `--shape-up`, require the original `pr.url`, `pr.head`, and `pr.base` from the parent’s Step 1. Compare them with `url`, `headRefName`, and `baseRefName` from one fresh `gh pr view --json number,url,headRefName,baseRefName` response at Step 1, when setting `BASE` in Step 2, and immediately before rebase delegation. Use that same response for the number or base at each check in place of the separate field queries. If the handoff is missing, a read fails, or any field differs, stop with `MISSING REQUIREMENT` before proceeding. Keep the original identity across restarts.

For a Linear shipping or recovery handoff, require the caller's `{fix-ci-guard}` and keep it across retries. If the owner must accept the revision before publication, verify the accepted tree and evidence before proceeding. Inspect checks and feedback, but stop with the caller's blocker before any rebase, edit, staging, commit or push that could change the accepted work.

Resolve stack membership before the loop can create or rewrite commits:

```bash
STACK_RESOLVED=$("${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/resolve-stack-membership.sh") || {
  echo "Stack membership could not be determined; stop before changing the branch." >&2
  exit 1
}
eval "$STACK_RESOLVED"
```

Set `IN_STACK=true` only for `STACK_MEMBERSHIP=local`; set it false for `none`. If membership is `remote`, stop: the PR is stacked on GitHub but not tracked locally. Follow `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/git/references/stack-checkout.md`: require a positive `STACK_NUMBER`, import from a clean working tree, restore the recorded entry branch, and revalidate membership before retrying on that branch. Authentication, API, parsing, and unexpected CLI failures must not fall through to the single-branch push flow.

### Step 2: Confirm the branch is in sync with the base

A stale branch can produce CI failures unrelated to the PR, wasting iteration cycles. Catch this before iterating.

```bash
BASE=$(gh pr view --json baseRefName --jq .baseRefName)
git fetch origin "$BASE"
git rev-list --left-right --count "origin/$BASE"...HEAD
```

If the left count is non-zero (the base has commits not in the branch), inspect what moved (`git log --no-renames --name-only --format= HEAD.."origin/$BASE"`) and whether it plausibly affects CI for this PR — it touches the same files or directories the branch changes, CI workflow/config files, lockfiles, or shared build tooling.

When `PLAN_SCOPE_ACTIVE=true`, fail closed without invoking `$trackbed:pr:rebase` or changing history if that movement plausibly affects CI: the recorded base and checkpoint remain part of the scoped provenance contract, so require a refreshed or explicitly re-authorized scoped plan before continuing. Otherwise note the drift and continue iterating.

When `PLAN_SCOPE_ACTIVE=false` and `REBASE_MODE=true`, the user already chose: take choice 1 below for any non-zero left count without asking, whether or not the movement looks CI-relevant.

When `PLAN_SCOPE_ACTIVE=false` and `REBASE_MODE=false`, the caller already chose: take choice 2 below for any non-zero left count without asking.

When `PLAN_SCOPE_ACTIVE=false`, `REBASE_MODE` is unset, and `AUTO_MODE=true`, decide from that inspection instead of asking: take choice 2 when the base movement clearly cannot affect CI for this Pull Request (for example, only unrelated paths moved); take choice 1 when it plausibly does, unless `gh pr view --json reviewDecision` reports `APPROVED` or `gh pr checks` shows every check passing, because a force-push there restarts green CI and can dismiss approvals for no gain. State the decision and its evidence in one line. Ask only when in doubt, which includes that approved-or-green case.

A rebase taken without asking, by `--rebase` or the auto-mode decision, runs at most once per invocation. If the branch is behind again after that proven push, note the drift and continue to Step 3 without rebasing.

When `PLAN_SCOPE_ACTIVE=false`, `REBASE_MODE` is unset, and `KEEP_UNRELATED_DRIFT=true`, never rebase without an answer. Take choice 2 without asking when no path that moved on the base is a file this Pull Request changes (`git diff --no-renames --name-only "origin/$BASE"...HEAD`), a CI workflow or configuration file, a lockfile, or shared build tooling, and say so in one line, such as `Base drift: kept — 4 commits behind origin/main; no moved path touches this Pull Request's files, CI, lockfiles, or build tooling.` When any moved path is one of those, or you cannot tell (including when the fetch failed), ask.

When `PLAN_SCOPE_ACTIVE=false` and no rule above has already decided, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/implementation/references/decision-request.md` and ask in that format by asking the user directly in chat. The work item is `PR #{PR_NUMBER}` unless the invoking workflow names its own. The evidence says how many commits the branch is behind `origin/$BASE` and lists the moved paths that touch this Pull Request's files, CI configuration, lockfiles, or shared build tooling, or says that none do. The `State:` line names the Pull Request and its pushed head and says nothing has been rebased or pushed in this run. Present exactly these choices, each with what it causes:

1. **Rebase then fix CI (recommended)** - Rebases onto `origin/$BASE` and force-pushes the Pull Request with a lease, which restarts CI and can dismiss approvals, then fixes CI on the new head. Immediately before delegation, repeat the Step 1 identity check under `--shape-up`. Otherwise re-query `gh pr view --json baseRefName --jq .baseRefName`. Require success and the same `BASE` recorded in Step 2. If it changed, stop under `--shape-up` and restart Step 2 only for other callers. Invoke `$trackbed:pr:rebase --force-push --base <BASE>` through the platform skill mechanism, substituting that confirmed PR target for `<BASE>`. When `SHAPE_UP_REBASE=true`, invoke `$trackbed:pr:rebase --shape-up --base <BASE>` instead, with the same substitution.

   Choice 1, whether selected, requested with `--rebase`, or decided in auto mode, uses the rebase workflow's safe unattended push mode, which preserves conflict, red-flag, and verification gates. Under `--shape-up` it uses the rebase workflow's auto mode instead; keep the conflicts it resolved and every red flag it reports under **POTENTIAL CONCERNS** for Step 12. If it proves that the rebase and push succeeded, return to Step 1 with the original parsed `fix-ci` modes still active, recheck base synchronization, then watch and fix CI. If it stops or cannot prove the push succeeded, stop this workflow with its blocker; do not watch the stale remote branch or silently choose the skip path.

2. **Skip rebase and fix CI** - Keeps the pushed head and fixes CI on the current base; the drift stays until a later rebase or the merge. Record that the reported base drift was accepted for this run and continue to Step 3 without changing history. Do not ask again during this invocation unless the Pull Request's base branch changes.

Do not run `git rebase` or force-push inline from this skill; the delegated rebase workflow owns stack handling and all history-rewrite safety gates.

Record the result as `BASE_DRIFT_OUTCOME` for Step 12: `in sync`, `kept — {N} commits behind origin/{BASE}; {reason}` (the reason names the rule or answer that kept it), or `rebased onto origin/{BASE} — {--rebase | --rebase --shape-up | auto mode | user's answer}`. Once a proven rebase sets `rebased onto …`, keep it for the rest of the invocation; a later pass through Step 2 does not overwrite it.

Before starting the fix loop, snapshot the pre-existing working-tree state so Step 8 can keep it out of fix commits:

```bash
git status --porcelain
```

Record this output as the **pre-existing dirty state**. Any file already modified or untracked here was not produced by the fix loop and must never be swept into a `[FIX PIPELINE]` commit.

When `PLAN_SCOPE_ACTIVE=true`, require this snapshot to be empty and require the scoped-plan entry proof to pass before investigating or editing feedback.

### Step 3: Check CI status first

```bash
gh pr checks --json name,state,bucket,link,workflow
```

The `bucket` field categorizes state into: `pass`, `fail`, `pending`, `skipping`, or `cancel`.

**Important:** If any **post-hoc review-commenting bots** still have `pending` checks, wait before proceeding. Run the Step 9 watcher with `--checks-only --until-finished`, so a check that already failed does not end the wait early. On `ready` or `red`, continue to Step 4; handle every other event as Step 9 says. These are services that post additional feedback comments to the PR once their checks complete — error trackers, coverage reporters, AI review bots, and hosted linter/code-analysis services (e.g. Sentry, Codecov, Cursor Bugbot, Seer). Key the wait on the category — does this check belong to a service that comments after completion? — not on any specific bot name. Waiting avoids duplicate work.

### Step 4: Gather review feedback

`gh api` auto-expands `{owner}` and `{repo}` from the current repo context. Substitute `$PR_NUMBER` (captured in Step 1) where the PR number is needed.

**Review comments and status:**

```bash
gh pr view --json reviews,comments,reviewDecision
```

**Inline code review comments:**

```bash
gh api "repos/{owner}/{repo}/pulls/$PR_NUMBER/comments"
```

**PR conversation comments (includes bot comments):**

```bash
gh api "repos/{owner}/{repo}/issues/$PR_NUMBER/comments"
```

### Step 5: Investigate failures

```bash
# List recent runs for this branch
gh run list --branch "$(git branch --show-current)" --limit 5 --json databaseId,name,status,conclusion

# View failed logs for a specific run (substitute the databaseId from above)
gh run view "$RUN_ID" --log-failed
```

Do NOT assume what failed based on the check name alone. Always read the actual logs. Before treating a failure as unrelated to the PR, confirm it with evidence such as `git blame` on the failing assertion or the base branch's CI history. A check that looks flaky gets one retry; if it fails again, treat it as real until the logs name the infrastructure cause.

Under `--shape-up`, investigate a suspected flake before requesting a rerun. A local pass or a pre-existing test alone does not establish an infrastructure failure. If the logs and code show a specific test defect such as asserting before asynchronous work completes, validate and fix it through Steps 6–9 even if it predates the branch. Preserve the assertion and verify the fix locally. Do not request a rerun first.

If the cause remains uncertain, use the one flaky-check retry without prompting when permitted. Confirm the run belongs to the current Pull Request head and retry only the affected CI jobs. If an explicit repository rule requires separate approval or the retry would recreate external environments, return the specific blocker when no safe fix remains. Never use an empty push to trigger CI.

### Step 6: Validate feedback

For each piece of feedback (CI failure or review comment):

1. **Read the relevant code** - Understand the context before making changes
2. **Verify the issue is real** - Not all feedback is correct; reviewers and bots can be wrong
3. **Check if already addressed** - The issue may have been fixed in a subsequent commit
4. **Skip invalid feedback** - If the concern is not legitimate, move on

### Step 7: Address valid issues

Make minimal, targeted code changes. Only fix what is actually broken.

When `PLAN_SCOPE_ACTIVE=true`, identify every file the fix requires and apply the scoped-plan membership rule before editing. If valid feedback needs any path outside `VALIDATED_SCOPE_PATHS`, stop before the first edit and return the scoped blocker; never widen scope from CI or review feedback.

### Step 8: Commit and push

**If `--fixup` mode is enabled:** See Step 8b below.

**Default (no flag):**

When `IN_STACK=true` or the invocation omitted `--no-consolidate`, run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/lib/git_operations.py"` before staging or committing changes. On any nonzero exit, stop and report its message.

When `PLAN_SCOPE_ACTIVE=true`, run the scoped-plan pre-staging proof first. It requires every dirty and staged path to satisfy the active exact-or-containment rule, reruns standalone eligibility for exact-file mode, and supplies the only path array that may be staged.

Stage only the files the fix loop actually edited in Step 7 — never `git add -A`, which would sweep pre-existing uncommitted work (including untracked `.env`-style files) into pushed commits:

```bash
git add <new-file> ...
git commit -F - -- <file1> <file2> ... <<'EOF'
[FIX PIPELINE] <descriptive message of what was fixed>
EOF
```

The paths after `--` keep files the user had already staged out of the commit. List every path the fix changed there, including deleted files and both names of a rename. Run `git add` only for files the fix created, including a rename's new name; the commit reads other edits and deletions from the working tree. Delete and rename with `rm` and `mv`, because the plugin's commit hook blocks a listed path whose removal is already staged. Unstage such a removal with `git restore --staged -- <path>`.

Compare `git status --porcelain` against the pre-existing dirty state snapshot from Step 2: files that were already modified or untracked before the loop started stay uncommitted. If such pre-existing state exists, warn the user (once) that it is being left untouched.

The `[FIX PIPELINE]` prefix marks commits as iteration fixes from CI or review feedback, making them easy to identify and consolidate later (see Step 11).

Push only after the branch chain is ready. When `PLAN_SCOPE_ACTIVE=true`, require non-stack membership, revalidate every committed path in `{scope-base-commit}..HEAD`, capture the full current `HEAD` as `{validated-push-head}`, and require the current branch to equal `{validated-plan-branch}` immediately before invoking `git push`. The validated head, not a branch ref that can move after the scope proof, is the only authorized push source:

```bash
if [ "$IN_STACK" = true ]; then
  gh stack rebase --upstack --no-trunk
  python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/git-rewrite/stack-publication.py" publish --state "$STACK_PUBLICATION_STATE"
elif [ "$PLAN_SCOPE_ACTIVE" = true ]; then
  git push origin "{validated-push-head}:refs/heads/{validated-plan-branch}"
else
  git push origin "$(git branch --show-current)"
fi
```

For a stack, restacking must succeed before `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/git-rewrite/stack-publication.py" publish --state "$STACK_PUBLICATION_STATE"`; never push the changed parent branch first.

When `PLAN_SCOPE_ACTIVE=true`, immediately require the local branch tip to remain `{validated-push-head}` and require the remote and Pull Request heads to equal that captured OID, then run the scoped-plan post-push checkpoint rule using the captured head and its tree. A moved local branch, failed push, or identity mismatch is a blocker, not permission to checkpoint an unvalidated tip or continue waiting.

### Step 8b: Fixup commit flow (when `--fixup` is enabled)

Read and follow the fixup commit flow from `references/fixup-flow.md`. This covers base branch detection, file-to-commit mapping, fixup commit creation, autosquash rebase, and force push with lease. Shared branches still require explicit collaborator coordination before any history rewrite or force push.

### Step 9: Wait for CI

Read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/git/references/pr-watch.md` and run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/pr-watch.py" --checks-only` as it describes: in the background where the host wakes you when it exits, otherwise in the foreground. It exits on the first event:

- `ready` (every check finished and none failed) or `red <checks>`: continue to Step 10.
- `conflict`: the Pull Request no longer merges into its base, so CI cannot finish. Return to Step 2 once per invocation, which decides about the rebase under its usual rules. If this invocation already rebased or Step 2 keeps the base, stop with a `MISSING REQUIREMENT` that names the conflict.
- `merged` or `closed`: stop and report it. Nothing is left to fix.
- `timeout`: after 30 minutes a check is likely stuck pending, through a runner outage, a missing webhook, or an external bot that never reported back. Name the pending checks from line 2 and surface `CONFUSION` so the user can decide whether to retry, ignore, or escalate.
- `error <why>`: GitHub could not be read. Stop with the reason as the blocker.

### Step 10: Repeat

Return to Step 3 if:

- Any CI checks failed
- New review feedback appeared

Continue until all checks pass and no unaddressed feedback remains.

When `PLAN_SCOPE_ACTIVE=true`, apply the scoped-plan blocker or success finalization before returning. Initial shipping mode returns the exact head/tree and scoped recovery payload to its caller; recovery mode also refreshes the archived lifecycle record so a later retry validates the new head rather than the stale pre-recovery checkpoint.

### Step 11: Consolidation phase

**Skip this step if:** `--fixup` mode was used, or `--no-consolidate` flag is set.

Read and follow the consolidation flow from `references/consolidation-flow.md`. This covers detecting `[FIX PIPELINE]` commits, choosing consolidation mode, mapping commits to targets, executing rebase, and force pushing. If `AUTO_MODE=true`, choose **Automated** without prompting; do not choose "Keep separate". On shared branches, consolidation still requires explicit coordination before any history rewrite. Consolidation may fold only `[FIX PIPELINE]` commits; stop if the rebase would drop or rewrite any other commit.

### Step 12: Return the remediation handoff

This return contract applies before every success or blocker exit, including exits reached before Step 11. Serialize the current producer-owned ledger as exactly one RFC 8259 JSON array and return it on one line:

```text
CI remediation JSON: [{"source":"ci|human_review|bot_review","summary":"...","disposition":"fixed|rejected|deferred|blocked","rationale":"..."}]
```

Emit `CI remediation JSON: []` when no CI failure or review-feedback item required investigation. Escape control characters, quotes, and backslashes per RFC 8259. Before returning, require every object to contain only the four documented keys and every enum value to be allowlisted. Also return `Base drift: {BASE_DRIFT_OUTCOME}` on its own line, or `Base drift: not checked` when the run stopped before Step 2 finished. After a `--shape-up` rebase, also return `Rebase concerns: ` followed by each red flag it bypassed, separated by `; `, or `none`. The handoff is the caller contract for explaining post-publication changes and review decisions; generated prose and commit subjects are not substitutes.

---

## Quality gate discipline

> "No gate can be skipped. If lint fails, fix lint — don't disable the rule."

A failing gate is signalling a real problem until proven otherwise. The fix is to fix the gate, not to silence it.

Do not silently:

- Skip a hook with `--no-verify` or equivalent flags.
- Add `eslint-disable`, `# noqa`, `@ts-ignore`, or a similar suppression comment to silence the specific failure.
- Delete, comment out, or mark-as-skipped a failing test.
- Lower a gate's threshold (coverage, complexity, bundle size) to make it pass.
- Remove the gate from the pipeline.

If disablement is genuinely warranted — a confirmed false positive, a test that asserts old behavior the PR intentionally changes, a rule the team agrees to retire — stop and surface a `MISSING REQUIREMENT` marker with the rationale. Get explicit user approval before committing the disablement. The user may approve, redirect, or provide a different fix. Silent disablement is never the answer.

---

## Exit Conditions

**Success:**

- All CI checks are green
- No unaddressed human review feedback
- Consolidation completed, Step 11 was skipped, or the user chose to keep separate commits under `--manual`
- In scoped mode, the final committed path set, Pull Request head, remote head, and archived recovery lifecycle all pass `references/scoped-plan.md`

**Ask for Help:**

- Same failure persists after 3 attempts (likely a flaky test or deeper issue)
- Review feedback requires clarification or decision from the user
- CI failure is unrelated to branch changes (infrastructure issue)
- Consolidation rebase failed due to conflicts (user must resolve manually)

**Stop Immediately:**

- No PR exists for the current branch
- A delegated rebase did not prove that its rewritten branch was pushed (surface its blocker; do not fall back to the skip path)
- A scoped branch's base moved in a way that plausibly affects CI (fail closed without rebasing and require a refreshed or explicitly re-authorized scoped plan)

---

## Tips

**GitHub:**

- Use `gh pr checks --required` to focus only on required checks
- Use `gh run view <run-id> --verbose` to see all job steps, not just failures
- If a check is from an external service, the `link` field provides the URL

**Choosing a mode:**

- **Default**: Working unattended, want `[FIX PIPELINE]` commits automatically consolidated once CI and review feedback are clear
- **`--manual`**: Working with others, want visible iteration history, prefer to choose how to consolidate at the end
- **`--fixup`**: Working alone, want clean history throughout, comfortable with force push
- **`--no-consolidate`**: Working in a context where history rewrite is undesirable and `[FIX PIPELINE]` commits should remain visible
- **Behind the base**: `--rebase`, `--no-rebase`, and auto mode settle whether to rebase as described in Step 2; an unscoped `--no-consolidate` run keeps unrelated drift and asks only when the drift can affect the Pull Request; `--manual` always asks

---

## Output markers

Use these markers so the user (and downstream tooling) can skim status at a glance. They are a **plugin-wide convention** for Addy-ported skills. Use them verbatim (uppercase, no decoration), one marker per line.

- **UNVERIFIED** — a claim not directly confirmed against the logs or code. `UNVERIFIED: log output was truncated at 500 lines; couldn't confirm the full failure trace`.
- **NOTICED BUT NOT TOUCHING** — a pre-existing failure or unrelated issue surfaced while investigating. `NOTICED BUT NOT TOUCHING: the flaky integration test on macOS has been red on main for a week, but it's outside this PR`.
- **CONFUSION** — can't decide whether a failure is real or infrastructure. `CONFUSION: the job timed out after 10 minutes; is this a test regression or a runner issue?`
- **MISSING REQUIREMENT** — a decision is needed before proceeding. `MISSING REQUIREMENT: the lint rule looks like a false positive, but disabling it requires your approval — proceed or redirect?`

---

## Verification

Before handing off, confirm:

- [ ] No lingering `UNVERIFIED`, `CONFUSION`, or `MISSING REQUIREMENT` markers are unresolved.
- [ ] Human review feedback is addressed or explicitly deferred with a `NOTICED BUT NOT TOUCHING` rationale.
- [ ] `CI remediation JSON` contains every investigated CI or feedback item with its final disposition and evidence-based rationale, and validates against the Step 12 schema.
