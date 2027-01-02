# pr:code-review

Review your branch before publishing or after fixes. For product, visual, and accessibility feedback use `trackbed:pr:product-review`.

**What this changes:** Writes `REVIEW_OVERVIEW.md` and can post Conductor diff comments. Leaves code alone unless you pass `--loop`, which applies eligible fixes and verifies them. Use `--inline` to skip the report file and `--no-diff-comments` to skip comments.

## Before you run it

- Work on a branch with changes relative to its base. Staged, unstaged, and untracked files are included. Use `--base` if the comparison branch is wrong.
- Check your [core tools](../../../README.md#core-tools), including Node.js 20+ for review completion. If you're new to the report, [follow the saved-cart example](../tutorial-review.md).
- In [Conductor Cloud](../review.md#conductor-cloud-coverage), the `security` aspect checks documented requirements and test evidence. It counts fully toward completion and provides no security assessment. Include acceptance criteria when you have them.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[aspects]` | Review only these aspects: `comments`, `tests`, `errors`, `types`, `architecture`, `code`, `slop`, `security`, `performance`, `removal`, `lean`, `refactor`, `simplify`, or `all`. Without any, the aspects that apply to the changed files run, at the [level](#options) the change's risk calls for. Use `all` to run every applicable aspect at full depth. |
| `[parallel]` | Deprecated spelling of `--parallel`. |

If an aspect you name or emphasize doesn't apply, the review stops before launching reviewers and asks you to clarify the scope. For example, `code types` on a spelling fix stops if no types changed. Use `code` for just the general review.

## Options

| Option | Effect |
| --- | --- |
| `--base <branch>` | Compare against `<branch>` instead of the detected base branch. |
| `--emphasize <dim>...` | Give these aspects more weight: a matching suggestion can be raised to Important. Takes the same aspect names, except `all`. |
| `--depth <balanced\|full>` | Raise the [review level](#options). `full` runs every applicable reviewer. It never lowers the level. |
| `--no-cleanup` | Skip the advisory cleanup aspects `lean`, `refactor`, and `simplify`. Useful for a second pass over a small fix. |
| `--previous-review <path>` | Read an earlier review from this file instead of the default report path for this run. |
| `--inline` | Reply with the findings in the conversation and write no file. Cannot be combined with `--visual`. |
| `--visual` | Also write `REVIEW_OVERVIEW.html`, an interactive page of the same findings. See [Visual Reports](../visual-reports.md). |
| `--loop` | After the review, apply fixes and review again until the findings are resolved. This edits files. |
| `--team` | Run the reviewers as a team that checks each other's findings, always at the `full` level. In Claude Code this needs Agent Teams enabled. |
| `--parallel` | Launch the reviewers at the same time instead of one after another. |
| `--subagent-model <model>` | Run the review agents on this model: a model class, a model ID, or `inherit`. See [Reviewer Models](../review.md#reviewer-models). |
| `--no-diff-comments` | In a Conductor workspace, do not post the findings as comments on the diff. |

**Review level.** A small, low-risk change gets fewer reviewers. The level comes from the [same risk signals](../review.md#review-levels) `trackbed:pr:triage-risk` uses, such as changed paths and size, and nothing written in the change can lower it.

| Risk | Level | Left out |
| --- | --- | --- |
| Low | `light` | `slop`, `types`, `architecture`, `lean`, `refactor`, `simplify` |
| Medium | `balanced` | `slop`, `lean`, `refactor`, `simplify` |
| High, or signals that cannot be read | `full` | nothing |

A lighter review says so in its first line and names each reviewer it skipped. For every reviewer, pass `--depth full` or ask for a full review.

## Examples

```text
# Review everything that changed on the current branch
/trackbed:pr:code-review

# Run every applicable reviewer, whatever the risk
/trackbed:pr:code-review --depth full

# Request the security and tests aspects against the develop branch
/trackbed:pr:code-review security tests --base develop

# Review, fix what was found, and review again until it is clean
/trackbed:pr:code-review --loop

# Re-check a small fix without the cleanup aspects, and reply in the conversation
/trackbed:pr:code-review --no-cleanup --inline
```

## What you get

Read `COMPLETE` alongside the [coverage line](../review.md#completion-evidence). It shows the level, aspects, security coverage, new launches, verified reuse, recorded results and completed stages. This evidence is self-attested. If a required reviewer cannot run and has no valid result to reuse, the review is incomplete, even for a tiny change.

- `REVIEW_OVERVIEW.md` in the repository root, or in Git-ignored `.context/` in a Conductor workspace: Critical issues, Important issues, and Suggestions, each finding with an ID, a location, a confidence score, and its evidence, followed by a recommended action. With `--inline` the same content arrives as a reply and no file is written.
- Closing counts for this invocation. Zero new launches can mean that every required result was verified and reused.
- With `--loop`, the fixes in your working tree.

An interrupted review can resume from its SQLite ledger within 24 hours if the scope and inputs still match and no job failed. If the existing run was started by an older plugin version, start a fresh full review.

Next, fix the findings with `/trackbed:pr:resolve-review`. The [review guide](../review.md#code-review) explains how findings are ordered and how to steer a review with your repository's own standards.
