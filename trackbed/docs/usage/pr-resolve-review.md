# pr:resolve-review

Apply in-scope findings from a review and run fast checks. The review can come from anywhere, including Conductor's Review button. You can also ask in chat, for example "fix these findings". To answer reviewers use `trackbed:pr:github-review-reply`.

**What this changes:** By default, the skill edits files and commits fixes locally. Its only GitHub write is to the description of your own open Pull Request. Outside `--implement-only`, it updates that description without asking when a finding requests only that change. It never pushes, posts replies, or resolves threads.

## Before you run it

- There is a review to resolve: a local report from a review skill, Conductor diff comments, a review in the conversation (a Review button result, another agent's review, or pasted text), or review comments on the branch's Pull Request.
- `gh` is authenticated when the review comes from GitHub.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[review\|url\|instructions]` | A pasted review, `REVIEW_OVERVIEW.md` or `.context/REVIEW_OVERVIEW.md` to select that local file, a Pull Request URL whose review comments are fetched from GitHub, or plain instructions such as "only security issues" that steer which findings are fixed and how. Without it, the skill looks for a local report first. It checks the ignored `.context/` directory for `REVIEW_OVERVIEW.md` in a Conductor workspace and the project root otherwise. It then checks Conductor diff comments, the conversation, and GitHub in that order. An old local report therefore wins over a review in the conversation when you type the command alone; paste the findings or pass `--source` to choose. When you ask in chat instead, the skill is told to use the findings you mean. |

## Options

| Option | Effect |
| --- | --- |
| `--team` | Fix findings in parallel with several agents, each owning its own set of files. It needs multi-agent execution (Agent Teams in Claude Code) and cannot be combined with `--implement-only`. It makes no commits; you commit the result. |
| `--implement-only` | Fix and validate only: no commits, no review file, no draft replies. It needs a structured list of findings as input and writes its result to `.context/resolve-review/implement-only-summary.json`. Set by `trackbed:pr:github-review-reply` and `trackbed:pr:review-convergence` when they delegate; you rarely need it. |
| `--granular` | Make one commit per finding instead of one commit for all fixes. |
| `--severity ...` | Process only findings of the listed severities: a comma-separated list of `critical`, `important`, and `suggestion`. The others stay untouched for a later run. |
| `--source local\|online\|conductor` | Read the review from one place only: `local` report files, `online` for GitHub review comments, or `conductor` for Conductor diff comments. |

## Examples

```text
# Fix the findings in the local review report
/trackbed:pr:resolve-review

# Fix only critical and important findings, one commit per finding
/trackbed:pr:resolve-review --severity critical,important --granular

# Fix the review comments on the branch's Pull Request
/trackbed:pr:resolve-review --source online

# Steer the run with an instruction
/trackbed:pr:resolve-review focus on the security findings
```

## What you get

With no findings supplied, a standalone run discovers reviews. `--implement-only` instead requires a nonempty scoped payload; a URL alone is not a payload. It never discovers other reviews, commits or posts to GitHub.

- For accepted behavior defects with a reliable check in scope, evidence from running it before and after the fix or an explanation of what could not be verified. For a standalone repair without a commit, use [debug:shift-left](debug-shift-left.md).
- The fixes committed on your branch as one `review:` commit, or one per finding with `--granular`. If a check that the fixes broke still fails after one repair attempt, nothing is committed and you are offered a rollback.
- The review report updated in place with a resolution status and the action taken for each finding. A review from GitHub or Conductor is recorded in `REVIEW_OVERVIEW.md` at the same default location, with a draft reply for each comment.
- The description of your own Pull Request updated when a finding asks for it, with the change named in the summary. A finding about someone else's Pull Request gets a proposed description instead.
- A recommended resolution for each finding that needs your decision. Reply with the finding and the option you choose, then run the skill again.
- Reopen a settled product or copy finding by naming its ID. If an approved fix fails, the report keeps the finding active with your chosen resolution for the next attempt.
- A summary of the changes with their commits, each check and its result, and counts of findings addressed, deferred, and waiting on a decision.

Uncommitted work is stashed while the skill runs and restored at the end.

**Resuming conditional cleanup.** When cleanup depends on a deletion, a standalone run shows one line in chat per partial group. Suppose you resume with `--severity suggestion` and the deletion is Important. The saved decision determines what happens next.

- **CR-001 open, Important excluded.** Both cleanup findings wait. Include Important to reconsider the deletion. Even if an interrupted run changed the code, the resolver checks the current result before releasing cleanup.
- **CR-001 addressed.** The resolver rechecks the follow-on cleanup and acknowledges the fallback as unnecessary.
- **CR-001 deferred.** The follow-on waits. The resolver rechecks the fallback without retrying the deletion.

The preview adds no approval step and stays out of the report. To reopen a deletion, include the severity of any fallback acknowledged solely because of that deletion. The resolver reopens them together and leaves completed cleanup and unrelated decisions alone.
