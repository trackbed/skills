# pr:product-review

Review how your changes affect product value, flows, and copy. Even with an app URL, the review filters out pre-existing problems. To audit the running app across flows, use [`trackbed:product:review`](product-review.md). For code quality, use `trackbed:pr:code-review`.

**What this changes:** Writes `PRODUCT_REVIEW_OVERVIEW.md` by default and can post Conductor diff comments. Leaves code untouched. Use `--inline` to skip the report file and `--no-diff-comments` to skip comments.

## Before you run it

- The review compares your branch with its base and includes staged, unstaged, and untracked changes. It stops if fetching the base fails or there are no changes.
- The product reviewer checks every changed file. Usability, visual, and accessibility reviews require UI changes. If you exclude `product` and no UI files changed, the review stops.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[app-url\|auto]` | Supply a URL or use `auto` to capture the screens your changes affect. Omit it for a code-only review. |

In an interactive session, `auto` asks you to confirm the detected URL. If no server answers, you can enter a URL or continue with code alone. A noninteractive run falls back to code alone if detection fails.

In Conductor Cloud or without a browser MCP server such as [Claude in Chrome](../mcp-servers.md#claude-in-chrome), the review uses code alone. The report says `Visual + Code` only if a reviewer examined the captured evidence and finished the review.

## Options

| Option | Effect |
| --- | --- |
| `--subagent-model <model>` | Run the review agents on this model: a model class, a model ID, or `inherit`. See [Reviewer Models](../review.md#reviewer-models). |
| `--categories a11y,ux,product,visual` | Run only the listed categories, or `all`. Without it, the product reviewer always runs, UX and visual run when UI files changed, and accessibility runs only when the project shows accessibility requirements. |
| `--threshold 0-100` | Report only findings with at least this confidence. The defaults are 90 for accessibility and 70 for the other categories. |
| `--base <branch>` | Compare against `<branch>` instead of the detected base branch. |
| `--parallel` | Launch the reviewers at the same time instead of one after another. |
| `--team` | Run the reviewers as a team that checks each other's findings. Enable Agent Teams in Claude Code or `multi_agent` in Codex. |
| `--inline` | Reply in the conversation without creating or updating the report file. Diff comments remain enabled unless you pass `--no-diff-comments`. Cannot be combined with `--visual`. |
| `--visual` | Also write `PRODUCT_REVIEW_OVERVIEW.html`, an interactive page of the same report. This works even for a code-only review. See [Visual Reports](../visual-reports.md). |
| `--no-diff-comments` | In a Conductor workspace, do not post the findings as comments on the diff. |

## Examples

```text
# Review the product and UI changes on the current branch
/trackbed:pr:product-review

# Reply in chat without saving a report or posting diff comments
/trackbed:pr:product-review --inline --no-diff-comments

# Also inspect the running app in a browser, detecting the dev server
/trackbed:pr:product-review auto

# Run only the accessibility and UX reviewers, against the develop branch
/trackbed:pr:product-review --categories a11y,ux --base develop

# Reply in the conversation and report only high-confidence findings
/trackbed:pr:product-review --inline --threshold 85
```

## What you get

- Find `PRODUCT_REVIEW_OVERVIEW.md` in the workspace’s Git-ignored `.context/` in Conductor or in the project root elsewhere. With `--inline`, the report arrives in chat instead.
- The report groups `PROD-NNN` findings as critical, important, and suggestions. Each has its file, confidence, user impact, and a recommended fix. The report also lists strengths and, when the product reviewer ran, open questions for the product owner.
- When a previous report is available, reruns keep the same IDs for matched findings. The report records acknowledged or skipped findings as settled until new evidence warrants reopening them.
- In Conductor, critical and important findings with a file and line are eligible for diff comments. Suggestions qualify when fewer than 10 active findings across all three groups have a file and line. The review skips duplicates and any comments it cannot safely check or post.
- The report is a working file. Do not commit it; `trackbed:workflow:cleanup-artifacts` removes it.

Next, fix the findings with `trackbed:pr:resolve-review`.
