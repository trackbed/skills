# linear:issue-define

Create an issue from a description or refine an existing issue by ID. Larger changes become a parent with one sub-issue per Pull Request. Where possible, the issue is specific enough for a coding agent to implement and verify without asking anyone. For implementation use `trackbed:linear:issue-implement`.

**What this changes:** Writes to Linear after draft approval. A delegated `trackbed:linear:breakdown-findings` batch can skip that prompt. Does not edit code.

## Before you run it

- The Linear MCP server is connected. See [MCP servers](../mcp-servers.md#linear).
- You are in the repository the issue is about. The skill reads its code, tests, and recorded decisions to answer questions before asking you.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[issue-id]` | An existing issue to improve: an identifier such as `ENG-123`, a `linear.app` issue URL, or a UUID. |
| `[description]` | What the new issue is about. Without an ID or a description, you are asked what to define. |
| `[file paths]` | Files to read for technical context. |
| `--` | Ends the options, so everything after it is read as input. |

## Options

| Option | Effect |
| --- | --- |
| `--auto` | Create a new issue with at most two clarifying questions instead of the full interview. You still approve the draft, unless a breakdown batch passes `--no-draft-approval`. It stops when the input names an existing issue. `trackbed:linear:breakdown-findings` uses it to create each of its issues. |
| `--ask` | With `--auto`, ask every relevant interview question before drafting. It is rejected without `--auto`, because the normal run already asks them. |
| `--no-draft-approval` | Create each issue in a `trackbed:linear:breakdown-findings` batch without asking you to approve its draft. That skill passes it unless you ask it for `--review-each`; any other use is rejected. |

## Examples

```text
# Create a new issue through the full interview
/trackbed:linear:issue-define Users cannot reset their password from the mobile app

# Improve an existing issue
/trackbed:linear:issue-define ENG-123

# Create an issue quickly from rough input, with a file for context
/trackbed:linear:issue-define --auto Export fails for large reports src/export/report.ts

# Create quickly, but answer every relevant question first
/trackbed:linear:issue-define --auto --ask Add an audit log for permission changes
```

## What you get

- For a new issue, likely duplicates and related issues first, so you can continue, link them, or improve the existing issue instead.
- A draft to approve, refine, or cancel: title, description, and metadata. For an existing issue, the draft shows what changed.
- Next to the draft, whether an agent could implement it as written, and what is missing if not. You can approve it anyway. A question only a person can answer is filed in the issue under `Open Decisions`, never guessed. The grade itself is not written to Linear.
- When the only human step is accepting the finished work, the draft names the owner, decision, evidence and pause point under Verification. The report shows `agent-ready-with-owner-review` and whether work can start. Approving the draft leaves that later decision open.
- If the work needs more than one Pull Request, the choice to split it into a parent with sub-issues, to narrow it to the first slice, or to cancel.
- After approval, the issue created or updated in Linear with its relations, and its URL. A split returns the parent and every sub-issue.
- If you cancel or Linear rejects the write, the full draft is printed so the work is not lost.

The run stops once the URL is returned. Implement with `trackbed:linear:issue-implement`; for a split, run it on each sub-issue in order, never on the parent.
