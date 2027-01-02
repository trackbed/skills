# Review Workflows

This guide covers reviewing your own branch, reviewing someone else's Pull Request, and the review phase that implementation workflows run for you. [Choose a review by task](../../README.md#i-have-code) or [walk through a branch with a bug](tutorial-review.md).

| You want to | Read |
| --- | --- |
| Review your branch before you open a Pull Request | [Code Review](#code-review) |
| Run reviewers on a cheaper or a specific model | [Reviewer Models](#reviewer-models) |
| Review one layer of a stack, or a whole stack | [Stacked Pull Requests](#stacked-pull-requests) |
| Understand the review that `issue-to-pr` and `plan-to-pr` run | [Review Convergence](#review-convergence) |
| See which Pull Requests wait on you | [Your Review Queue](#your-review-queue) |
| Review a Pull Request you were asked to review | [Reviewing Someone Else's Pull Request](#reviewing-someone-elses-pull-request) |
| Continue a review that was cut off | [Resuming Interrupted Reviews and Audits](#resuming-interrupted-reviews-and-audits) |

## Code Review

**For findings only**, run `/trackbed:pr:code-review`. It writes `REVIEW_OVERVIEW.md`, or replies in chat with `--inline`. In Conductor, add `--no-diff-comments` to skip posting findings on the workspace diff.

**To act on the report**, [resolve the findings](usage/pr-resolve-review.md) with `/trackbed:pr:resolve-review`. It edits files and commits fixes locally. It doesn't push, but can update your own open Pull Request's description if a finding calls for it. Recheck with `/trackbed:pr:code-review --no-cleanup` to skip advisory cleanup.

Reviews collect repository-relative paths from the repository root, even when started in a subdirectory. Non-ASCII names, spaces, tabs, quotes, and backslashes retain their spelling. Filenames containing newline bytes stop collection because the shared scope field uses newlines between paths. Each review keeps its own artifact exclusions.

Code, product, GitHub, review reply, convention, overengineering, and copy reviews save their reports in the workspace’s Git-ignored `.context/` in Conductor and in the project root otherwise. Visual pages go beside their Markdown reports.

A run does this:

1. It finds the base branch and collects what changed: committed, staged, unstaged, and untracked files.
2. It measures the change's risk, then starts the reviewers that apply to those files at that [level](#review-levels), such as the ones for tests, error handling, types, security, and performance.
3. It keeps every finding on a line you added or changed, judges whether your changes caused the rest, and flags review suggestions that would themselves add clutter. Findings it filters out stay listed in the report with the reason.
4. It writes the report. Nothing in your code changes unless you pass `--loop`.

`REVIEW_OVERVIEW.md` lists Critical issues, Important issues, and Suggestions. Each finding has an ID, a location, a confidence score, and its evidence, and the report closes with a recommended action. `/trackbed:pr:resolve-review` reads the same file to fix the findings it can fix safely.

The report goes in the repository root. In a Conductor workspace whose `.context/` folder Git ignores, it goes in `.context/` instead, so it never shows up in `git status`. Resolving the review, review convergence, and `/trackbed:git:fixup` read it from the same place, and `/trackbed:workflow:cleanup-artifacts` and `/trackbed:workflow:suggest-next` look in both.

### Repository Standards and Review Policy

A repository can steer reviews with files it already keeps:

- `pr:code-review` and `pr:convention-review` read `CONTRIBUTING.md` and `CODING_STANDARDS.md` at the repository root, in `.github/`, or in `docs/` as documented standards.
- `pr:code-review` also reads `REVIEW.md` at the repository root and in every ancestor directory of a changed file. Every reviewer gets the checks it adds, and its severity definitions, exclusions, and caps apply once during aggregation. `## Coverage Status` counts the findings the policy removed or regraded.
- Both skills read these files as they exist at the merge base, so a branch cannot loosen its own review. A changed `REVIEW.md` is reported as not applied.

### Review Levels

A default review runs at `light`, `balanced`, or `full`, chosen from the deterministic risk floor of everything under review, including uncommitted work. Below `full` it leaves out advisory reviewers only; the [usage guide](usage/pr-code-review.md#options) lists them.

- `--depth balanced|full` raises the level. `--team`, explicit aspects (including a typed `all`), and risk signals that cannot be read always use `full`.
- A reduced report opens with a line naming each skipped reviewer and why, and cannot be sealed without it.
- `pr:github-review` and `pr:review-convergence` always run code review with `--depth full`. Convergence scales through its own [review profiles](#review-profiles).

### Skipping Advisory Cleanup

`pr:code-review --no-cleanup` excludes only the advisory `lean`, `refactor`, and `simplify` dimensions. Removal review remains independently applicable.

- The execution plan retains default `all` scope with `noCleanup: true`, records the skipped dimensions, and can seal and pass convergence's `--aspects all` completion check.
- Combining the flag with explicitly requested cleanup aspects or cleanup emphasis is rejected.

### Closeout Loop and Re-Reviews

- `pr:code-review --loop` runs only when you typed the flag or asked for review findings to be fixed; a review the model starts on its own never edits files.
- The loop ends with a three-block summary of what it changed, what it left alone and why, and its remaining concerns. If its independent verifier fails, the loop reports termination as unverified instead of clean.
- On a re-review, a finding marked `acknowledged` or `skipped` stays settled unless the new review brings new evidence of a real defect; a finding re-raised that way needs a maintainer decision.

### Challenge, Delete, Simplify

This is how code review decides what to recommend when findings overlap. It uses a **challenge → delete → simplify** sequence: establish the required outcome, question unsupported implementation assumptions, consider removing unnecessary mechanisms, then simplify what remains.

- Standard and Team Mode reviews reconcile deletion and cleanup findings, so they do not recommend polishing code proposed for removal.
- Conditional cleanup remains a separate tracked finding.
- Resolution validates dependency graphs, processes connected findings sequentially after each dependency has a verified outcome, and keeps correctness and security findings ahead of cleanup.

### Completion Evidence

A review counts as finished only when every reviewer it planned has reported. To prove that, `/trackbed:pr:code-review` records a frozen applicability plan, actual invocation IDs, saved reviewer results, and every required post-processing stage. Default `all` runs every applicable reviewer the review level includes; explicit aspect filters remain supported.

- All modes, including `--team`, `--inline`, and loop reruns, require a locally validated completion seal tied to the current Git scope and exact report.
- Missing reviewers, skipped stages, or stale evidence mean `INCOMPLETE`, even with zero findings.
- Review convergence and the closeout loop recheck the seal before accepting the review.
- The helper requires Node.js 20+, Git, and Python 3 with the standard `sqlite3` module. On Windows, run it under WSL.
- The plan, job state, and saved outputs live in one SQLite database outside the worktree. Keep it until consumers finish.
- Each return must match its active invocation ID. A resume checks the new inputs and verifies saved results before requeueing interrupted jobs. Start a fresh review for ledgers older than version 4. The helper leaves the old evidence directory intact.
- Read the coverage line alongside `COMPLETE`. It gives the level, aspects, security scope and separate counts for launches and reuse. Zero launches can be valid when every result was verified and reused.
- Each finding kept by the filter links to a final finding or gives a reason for its later disposition. Merged findings can share one final ID.
- This evidence is self-attested and does not independently prove host execution.

The [development guide](development.md#review-completion-checks) lists the regression checks and live evaluation cases for this evidence.

### Conductor Cloud Coverage

**A completed code review in Conductor Cloud can proceed to shipping without a security assessment.** When the `security` aspect applies and the host sets `CONDUCTOR_IS_LOCAL=0`, `trackbed:pr:code-review` automatically assigns `trackbed:requirements-reviewer`. This also applies when you request or emphasize `security` explicitly. All other environments keep `trackbed:security-reviewer`.

The Cloud reviewer checks the changed behavior against the supplied requirements, project documentation and test evidence. For example, if two validators share four text sizes, it compares each list with the specified choices and identifies which sizes the tests actually exercised. It reports missing evidence separately.

The report names the reviewer and states that no security assessment ran. A successful check counts in full for review convergence, including reruns and post-CI validation. Failed or missing jobs still block completion. If the host would select a different reviewer, start a fresh review.

## Reviewer Models

PR review subagents default to the orchestrator's own model. This applies to `pr:code-review`, `pr:product-review`, `pr:convention-review`, and `pr:overengineering-review`, including their validation passes, team modes, and review reruns.

### Stepping Reviewers Down One Class

With `TRACKBED_REVIEW_SUBAGENT_LEVEL=lower`, reviewers instead step down one model class:

| Host   | Orchestrator → reviewer                     |
| ------ | ------------------------------------------- |
| Claude | Fable → Opus; Opus → Sonnet; Sonnet → Haiku |
| Codex  | Astra → Sol; Sol → Luna                     |

Haiku and Luna stay at their own class. `TRACKBED_REVIEW_SUBAGENT_LEVEL` accepts `same` (the default when unset) or `lower`; any other value stops the review with an error.

- In Claude Code, put it in the `env` block of `~/.claude/settings.json` (or a project `.claude/settings.json`).
- In Codex, export it in the shell environment Codex inherits.

```json
{ "env": { "TRACKBED_REVIEW_SUBAGENT_LEVEL": "lower" } }
```

An explicit `--subagent-model` flag or conversational reviewer-model choice still wins over the setting.

In Claude Code, a reviewer on a model other than the orchestrator's does not inherit the session's effort level. The review passes the orchestrator's level when it can read it, and otherwise reports once that the stepped-down reviewers run at their model's default effort.

### Overriding One Run

Pass `--subagent-model <model>` to any of the four review skills above, `pr:github-review`, or `pr:review-convergence`. The value can be a model class, a runtime-supported model ID, or `inherit` to use the orchestrator's model.

```text
/trackbed:pr:code-review --subagent-model opus      # Claude reviewers use Opus
$trackbed:pr:code-review --subagent-model sol      # Codex reviewers use the runtime's Sol model
/trackbed:pr:product-review --team --subagent-model inherit
/trackbed:pr:review-convergence --subagent-model inherit --requirements <authoritative requirements>
```

- The flag takes precedence over conversational reviewer-model preferences and the level setting.
- It persists through team passes and reruns, and must precede `--requirements` when that sentinel is used.
- Unsupported explicit choices stop with an error; unknown or unavailable automatic defaults retain host defaults with a reported limitation.
- GitHub review and review convergence preserve the orchestrator class when delegating these skills, so any step-down happens once.
- Implementation agents and different-provider adversarial reviews retain their own model policies; `--adversarial-model` controls the latter separately.

### Codebase Audits

The same setting and flag select subagent models for the codebase audits: scan agents and `--ranked` reviewers in `/trackbed:code:refactor-opportunities`, dimension agents in `/trackbed:code:agent-readiness`, and in-repo raters in `/trackbed:code:outside-view`.

Defaults stay on the orchestrator's model. `lower` cuts audit cost at some risk to finding depth, and outside-view's opt-in `--cross-model` rater keeps its own provider policy.

## Stacked Pull Requests

Review skills recognize stacked Pull Requests, from gh-stack tracking or from chained open Pull Requests, and review one layer at a time.

- `pr:code-review`, `pr:product-review`, `pr:convention-review`, `pr:overengineering-review`, `pr:gut-check`, `pr:hindsight`, and `pr:triage-risk` diff a gh-stack layer that has no Pull Request yet, or that needs a restack, against the layer below instead of the trunk.
- Their reviewers check the layers above before calling new code unused, treat each layer as mergeable on its own, and send findings about lower layers to the Pull Request that owns them.
- Reports name the layer on a `Stack:` line.
- `pr:github-review` applies the same rules to someone else's stacked Pull Request, and `pr:review-convergence` keeps remediation commits on the reviewed layer.
- For a manually chained branch without a Pull Request, pass `--base <parent-branch>`.
- Stack context follows up to 16 layers in each direction. It reads another layer from a local ref only when that ref is at or ahead of the layer's Pull Request head, so a stale local branch never stands in for it.

### Reviewing a Whole Stack

`/trackbed:pr:github-review <pr> --stack` reviews the whole stack a Pull Request belongs to, before you review its layers one at a time. It writes `GITHUB_STACK_REVIEW_OVERVIEW.md` and nothing to GitHub.

- It measures each layer against its parent: production, test, database, generated, and other lines, plus review state, checks, and whether the layer needs a restack.
- It reads the files several layers change as they end up at the top of the stack. It also checks the database changes as a set and flags migration numbers that collide with the trunk.
- It plans the per-layer reviews: foundation layers first, then the layers with the most production code. It also names the bottom layers that are ready to merge.

## Review Convergence

`/trackbed:pr:review-convergence` takes a clean committed feature branch through ordered review gates, bounded remediation, and final verification against frozen requirements. `trackbed:linear:issue-to-pr` delegates its prepared branch to it after implementation. The same phase is also used by `trackbed:code:plan-to-pr`, which preserves its own requirements and scope contract.

The [review-convergence definition](../skills/pr:review-convergence/SKILL.md) owns this behavior.

### Gates

The phase opens with one `/trackbed:pr:gut-check` pass, then runs applicable gates in this order:

1. `/trackbed:pr:code-review`
2. `/trackbed:pr:convention-review`
3. `/trackbed:pr:overengineering-review`
4. `/trackbed:code:refactor-opportunities pr`

Add `--adversarial-review` to require a final review from the opposite model provider after the ordinary gates reach a no-change candidate. Optional `--adversarial-provider` and `--adversarial-model` values select that reviewer explicitly. Any unavailable provider, malformed result, degraded coverage, or tree mutation blocks convergence.

`trackbed:linear:issue-to-pr --adversarial-review` forwards the same request. Convergence then runs Gate 5 only for medium- and high-risk work, and a Critical or Important finding the run wants to reject or downgrade comes to you as a decision, unless it concerns code the Pull Request didn't change.

### Requirements

Callers such as `issue-to-pr` and `plan-to-pr` freeze the requirements that convergence verifies against. When you invoke `/trackbed:pr:review-convergence` directly on a clean committed feature branch:

- with no requirement argument it derives the contract from the current conversation;
- with `--derive` it drafts a contract from conversation and committed branch evidence, asks targeted questions, and requires explicit user approval;
- with one Linear issue identifier or URL it performs a read-only Linear MCP lookup;
- with `--requirements <authoritative requirements>` it uses the supplied block.

### Remediation Budget

One bounded remediation budget prevents churn.

- Direct and normal internal invocations can set it to one through five fix-and-rerun rounds with `--rounds <1-5>`, defaulting to five and stopping early on convergence or diminishing returns.
- `issue-to-pr` and `plan-to-pr` instead always forward a budget of two, which their own `--cycles <1-5>` flag overrules.
- When the budget is used up and a required finding is still open, review runs one extra cycle without asking if the last cycle made progress, nothing needs your decision or access, and fewer than five cycles have run. It runs at most once per run, fixes only the open required findings, and still ends with a full-scope pass and full verification. The report shows `extra cycle=ran` when it did.
- With `--strict`, every review finding receives an evidence-based disposition rather than blind implementation.

When review stops with a required finding still open, or with a finding only you can decide, it asks one [decision request](shipping.md#decision-requests). Findings that one answer settles share a decision. Each option says what it does next and how many fix cycles it costs. A direct run shows you the request; `issue-to-pr` and `plan-to-pr` show it unchanged with their own `State:` line.

### Fix Batches

`pr:review-convergence` keeps review spend proportional to risk and to what actually changed. Each quality round runs every applicable gate read-only and collects findings, then fixes the accepted ones as one batch that consumes one remediation cycle.

In standard mode only an accepted Critical, Important, or `OVERDONE` finding, or a verification failure, opens a batch. Advisory items join an open batch or are reported as deferred, so polish never buys another review round.

### Review Profiles

Review depth follows the branch's deterministic risk floor, computed by the same signals `/trackbed:pr:triage-risk` uses, with repository policy read only from the default branch. Both callers accept `--depth balanced|full` to raise the profile; nothing in the diff can lower it.

| Profile | Selected by | Gates | After each fix batch |
| --- | --- | --- | --- |
| `light` | `low` risk floor | gut check, code review without the advisory cleanup dimensions, convention review only on an explicit trigger, overengineering review; no refactor scan | one full-scope closing pass |
| `balanced` | `medium` risk floor | all applicable gates, with convention review only on an explicit trigger | one full-scope closing pass |
| `full` | `high` risk floor, `--strict`, or `--depth full` | all applicable gates | a delta round scoped to the fix, then a full confirmation pass |

- A closing pass runs code review with `--no-cleanup` over the whole branch plus only the gates the fix made relevant.
- The delta round uses `--base <pre-batch-commit>`, `--no-cleanup` on `pr:code-review`, and a reused `--baseline` for `pr:convention-review`.
- The loop closes when a full-scope pass changes nothing.
- The advisory `code:refactor-opportunities` scan runs at most once, on the final candidate.
- `pr:overengineering-review` carries findings whose cited regions are unchanged forward without re-justifying them.
- The handoff reports `Review profile:` and `Review cost:` lines from the run-state ledger.

In Claude Code, `linear:issue-to-pr` and `code:plan-to-pr` run convergence inside one delegated agent so review turns stop re-reading the implementation conversation.

### Handoff and Validation

At every terminal handoff after review activity begins, convergence returns a human-readable overview of every retained finding and focus item it did not fix, grouped as required unresolved work, deferred optional work, rejected reviewer findings, and remaining review-focus notes.

A caller-only validation mode instead reruns the applicable gates once when authorized CI or review-feedback fixes change the tree. After CI repair, `issue-to-pr` and `plan-to-pr` pass `--verified-tree` and the earlier profile, so the validation-only pass reviews only the CI remediation, never more lightly than before.

## Your Review Queue

`/trackbed:pr:review-queue` reports which Pull Requests wait on your review and where each one stands. Its table always lists the Pull Request's title and link, its author, the linked Linear issue, CI, how long it has waited, whether it looks ready for review, and your part. It posts to GitHub only when you pick [finished reviews to post](#posting-finished-reviews); it never approves, re-runs jobs, or merges.

- **Waiting** counts from your latest review request, or from when a draft was marked ready after that request.
- **Ready?** is an estimate from GitHub state, so you do not review code that is about to change.
  - "No" means the author still owes work: a draft, a title or label that says unfinished, merge conflicts, a failing required check, or another reviewer's changes request with no push since.
  - "Probably" means something is still open or in motion: CI running, unresolved threads from other reviewers, a base that is another Pull Request's branch, or no description.
  - A failing check that looks like a flake counts as "Probably", not "No".
- **Linear issue** comes from the title, then from a Linear link or a line such as "Fixes ABC-123" in the description, then from the branch name.
- **Your part** covers an unsubmitted pending review, which its author cannot see yet, your unresolved threads, a re-request after your earlier review, and an approval that a later push made stale.
- **CI** ignores checks from runs that a newer run of the same workflow and event replaced, so a cancelled duplicate run does not make a passing Pull Request read as failing. A skipped run replaces nothing, so it cannot hide an earlier failure.
- **Rechecks** pass the previous snapshot time as `--since` and the earlier Pull Requests as refs. GitHub drops you from the requested reviewers once you review, and a Pull Request merged without your review keeps the request, so `--since` searches for both and the report names each change.
- **Scope:** only the repository you run it in, and only requests made to you personally, not requests to a team you belong to. `--repo OWNER/NAME` searches another repository, and `--all-repos` searches every repository you can read.

To review one of them, run `/trackbed:pr:github-review` with its URL.

### Your Own Open Pull Requests

`/trackbed:pr:review-queue --mine` turns the view around: it lists the open Pull Requests you authored and gives each one exactly one state and one next action. It only reads, and plain code computes it without a model, so a timer can run the same script later.

- **States** apply in a fixed order, and the first match wins: draft, conflicts, CI failing, AI feedback, human feedback, CI running, behind, awaiting review, ready, and unknown. A merge state GitHub has not computed yet is read once more before it counts as unknown.
- **Next actions:** `/trackbed:pr:shape-up` for conflicts, failing CI, AI reviewer threads, and a branch that is behind; `/trackbed:pr:github-review-reply` for feedback from a person; your merge decision when it is ready; waiting while CI runs or a review is missing; nothing for a draft. A branch that is behind gets a rebase only when nothing else applies.
- **Worktree:** each Pull Request names the clean local worktree that has its branch checked out at the published head, following the batch rebase's rules. When there is none, such as a dirty worktree or a stacked branch, the next action says so instead of naming a run.
- **Rechecks** pass the previous snapshot time as `--since`, which also lists the Pull Requests that merged or closed since then.

The [author mode reference](../skills/pr:review-queue/references/author-mode.md) documents the states, next actions, and JSON fields.

### Review Workspaces in Conductor

In a local Conductor workspace whose agent has Conductor's workspace tools, the queue also looks for each waiting Pull Request's review workspace and adds a `Workspace` column.

- **Finding a workspace:** it matches a workspace whose branch is the Pull Request's branch, as when Conductor opens a workspace from a Pull Request, or whose name holds the reference, such as `acme/web#412`. It also searches the repository's chats once for a review command that was run with a Pull Request URL, which finds a review started in another workspace. A chat that only suggests the command does not count.
- **Where the review stands:** running, waiting for your answer, stopped on an error, or idle with what it reached, such as the recommended verdict. A review older than the latest push or request is called out.
- **Starting reviews:** the report ends with one offer to start `/trackbed:pr:github-review` for the Pull Requests that have no workspace, look ready, and have no pending review of yours. Nothing starts until you answer yes and name which. Each one gets its own new workspace named `Review OWNER/NAME#N`, which the next queue run finds.
- **What a started review may do:** it only reports. It posts nothing to GitHub until you confirm, in its own workspace or in the queue chat, because the queue never adds `--draft-review`.

The queue never messages, cancels, or archives a chat or a workspace. The [proposed decision](decisions/2026-11-21-review-queue-conductor-workspaces.md) records why it stays model-invocable.

### Posting Finished Reviews

The queue previews the GitHub account, repository, verdict, full review text and inline comments, with links to the reports. The verdict is advice. Every submission is a comment from your account, without an AI notice. For approvals, formal change requests or edits, use the individual review workspace.

- If every preview is complete, reply “post all as comments” or name the reviews, for example “post 412 and 415 as comments”.
- If any preview is incomplete, name only complete reviews. “All” or a selection containing an incomplete review posts nothing. Inspect incomplete reviews in their own workspaces. A finding that GitHub cannot anchor stays in the report and does not by itself make the review incomplete.
- Only your next reply in this chat counts. Use commas or “and” between numbers. A range or a request that also starts workspaces authorizes neither action.
- If the outcome is uncertain, inspect GitHub before doing anything else. Never repeat the batch. Re-list the queue and make a fresh selection only for reviews you know were not posted.
- **Skipped, with the reason:** an unfinished review, a head or target branch that changed since the review, a pending review of yours, and a head you already reviewed. The checks run at the offer and again before each post.
- **Where it looks:** the worktrees of the current repository, where `/trackbed:pr:github-review` saves each finished review in the Git directory.

The [proposed decision](decisions/2026-12-22-review-queue-posts-finished-reviews.md) records why the queue posts the reviews itself instead of passing your approval on.

## Reviewing Someone Else's Pull Request

`/trackbed:pr:github-review` reviews a GitHub Pull Request as the assigned reviewer.

Both `trackbed:pr:github-review` and `trackbed:pr:github-review-reply` inspect deleted lines at the merge base, full multi-line ranges, and whole files for file-level comments. They relocate outdated anchors before judging the current code and exclude unsubmitted feedback. The reply skill skips dismissed review summaries unless `--all` is set.

GitHub review, reply, and resolution workflows read every page of feedback, including replies within long threads. If the helper cannot complete the thread read, each workflow reports that resolution state is unknown before using REST-only feedback.

### Linked Linear Issues

`pr:github-review` also checks linked Linear issues discovered in the PR title, description, branch, and linking comments, including integration comments. It runs `linear:review-pr` for each in-scope issue and merges requirement findings into the normal review, deduplicating existing conversations.

- The report includes per-issue requirement evidence and coverage gaps.
- Linear access is needed only when issues are linked; unavailable issue context is reported while the code review continues.
- `--fresh` and `--code-only` still include this requirements check.
- Its delegated code and product reviews launch their reviewers in parallel; pass `--sequential` to run them one at a time.

### Re-Reviews

When you reviewed a Pull Request before, `pr:github-review` reviews only what changed since your last review.

- Your last review is the newest approval, change request, dismissed review, or comment review with a summary that you submitted. Single comments and thread replies do not count.
- After a rebase or restack, commits whose patch is unchanged count as already reviewed, so a restack alone runs no code review. Your open threads are still checked against the new code, and linked Linear issues are still audited in full.
- When the changes cannot be isolated, the whole Pull Request is reviewed. `--full` always reviews all of it.
- Patch matching preserves whitespace, including string contents and indentation. Removing or replacing a reviewed patch requires a full review; failure to resolve the stack trunk also keeps the full scope.
- Your last review can also be the local report of an earlier run on this Pull Request, when it is newer than your last submitted review. The untracked report must match the digest saved for your GitHub account in this checkout. Incomplete coverage keeps the whole diff in scope so failed passes can run again.
- After a review, ask in chat to pull the latest changes and re-review them, in the same conversation or a new one. The re-review lists each earlier finding as addressed, still open, or unclear, and it keeps still-open findings as draft comments. Once a review of another Pull Request has replaced the report, pass the earlier `Reviewed head` with `--since <commit>`.

### What It Writes to GitHub

`pr:github-review` is report-only by default. Inspecting the PR, running its tests, and preparing findings, a verdict, or review text never write to GitHub, and invoking the skill or asking it to review a PR is never confirmation. Only your own `--auto` flag posts a review without a separate confirmation.

Its only writes are:

- **One pending review.** With confirmation or `--draft-review`, it creates one unsubmitted pending review containing only eligible inline comments.
- **One review submission**, after you send a separate message such as `Post the prepared review to PR 8683 as request changes` (or `as comment`, `as approve`). A bundled checker refuses any other wording, and the skill takes the review event only from the checker.
- **One automatic submission** with `--auto`, instead of the other two. It posts the eligible inline comments, and an approval if that is the verdict. The review and each comment say that an AI agent wrote them and that you have not personally reviewed them. It never submits a change request. See [Posting Without Asking](#posting-without-asking).

`/trackbed:pr:review-queue` can also post the finished review as comments after you [pick it there](#posting-finished-reviews).

It never replies to or resolves threads, dismisses reviews, edits PR metadata, pushes, or merges; it hands you the prepared text instead.

### Posting Without Asking

`pr:github-review --auto` posts the finished review from your GitHub account without showing it to you first. A bundled script marks everything it posts:

- The review opens with a notice that an AI agent reviewed the Pull Request from your account, and that you have not personally reviewed the comments or the approval.
- Every inline comment ends with the same statement.

| Verdict | What is posted |
| --- | --- |
| Approve | An approval, with any minor comments. |
| Comment | A comment review. |
| Request changes | A comment review whose notice says that the agent recommends changes before merging. It does not block the merge; request changes in GitHub if you want that. |

The approval counts toward the repository's required reviews like any other approval from you. It is withheld, and the review is posted as comments, when part of the review failed or when the Pull Request contains text that tries to steer the review. Every automatic run looks for such text in the whole Pull Request. After an automatic review with a failed part, the next one covers the whole Pull Request again.

Nothing is posted when the Pull Request is your own, is not open, or gets new commits or a new target branch during the review. After a new target branch, run the command again with `--full`. The same applies when you have a pending review on it or already reviewed its latest commit. These checks run before the review starts and again before posting. The local report is written before anything is posted and records exactly what was sent.

`--auto` counts only for the message you type it in. Prepared replies to existing threads stay in the report. A posted automatic review counts as your last review, so the next run covers only newer commits unless you pass `--full` or part of that review failed.

### Clarity Check

When `pr:github-review` drafts any inline comments, it also runs a clarity check before writing the report. Fresh readers see only the lines GitHub shows above each comment: one reads as the PR author in a second language, the other as a teammate a day later.

- Each reader paraphrases, questions, and scores every comment.
- The skill verifies their points in the code, fixes and re-anchors the comments, and has a new reader confirm the result.
- The check takes about 30–50 minutes and never writes to GitHub.

Pass `--no-clarity-check` to skip it.

## Resuming Interrupted Reviews and Audits

Interrupted reviews resume. After a session-limit reset or restart, ask to continue, or re-run `/trackbed:pr:code-review` on the same unchanged tree or `/trackbed:pr:github-review` on the same PR head with the same review arguments within 24 hours.

- Code review reuses every reviewer that finished and relaunches only the ones that did not; a failed reviewer still needs a fresh run.
- GitHub review reuses saved review passes, drafts, and completed clarity-check stages from `.context/pr-github-review/`, which must be git-ignored. It reads the current GitHub conversation again when the run includes it.
- Team Mode and `--loop` reruns always start fresh.

Interrupted audits resume too. After a session-limit reset, re-run `/trackbed:code:refactor-opportunities` (with or without `--ranked`), `/trackbed:code:agent-readiness`, or `/trackbed:code:outside-view` with the same arguments on unchanged files within 24 hours. Finished agents' results are reused from `.context/`, and only unfinished agents launch again. Resume needs `.context/` to be git-ignored.
