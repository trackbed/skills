# pr:generate-description

Draft a title and body from the diff, commits, and linked Linear issue. Use `--check` to compare an existing description against the diff.

**What this changes:** Updates your open Pull Request on GitHub without prompting by default. With `--no-update` or without an open Pull Request, it prints the text in chat. For UI changes, even an output-only run can start the local dev server and save screenshots or recordings under `.trackbed/pr-evidence/`. Use `--no-capture` to skip automatic capture.

## Before you run it

- To update a Pull Request or run `--check`, `gh` is installed and authenticated.
- `--check` needs a Pull Request for the current branch.

## Options

| Option | Effect |
| --- | --- |
| `--manual` | Ask clarifying questions before writing, print the result for copy-paste without updating a Pull Request, and offer to save it to a file. |
| `--no-update` | Print the title and body and never change an existing Pull Request. With `--check`, report only, without the offer to update. Skills that delegate to this one pass it. |
| `--check` | Compare the open Pull Request's title and body with the diff and report where they disagree, instead of writing a description. After important or critical drift, it asks once before it regenerates and updates the Pull Request. |
| `--strict` | With `--check`, also report suggestion-level drift, such as a claim that cannot be tied to the diff. |
| `--no-capture` | Skip automatic media reuse and capture. |
| `--base <ref>` | Compare against `<ref>` instead of the detected base branch. |
| `--base-commit <oid>` | Pin the comparison to this full commit ID, together with `--base`. Set by `trackbed:pr:create` when it delegates; you rarely need it. |
| `--linear-issue <ISSUE-ID>` | Use this Linear issue as context instead of the ID read from the branch name. |
| `--evidence-manifest <path>` | Add existing or fresh captures to this staged evidence run and reference its images in the body. Works only with `--no-update`. Set by `trackbed:pr:create`, which uploads them. |
| `--independent-review-line <line>` | Put this one-line record of an independent review in the body unchanged. Works only with `--no-update`. Set by `trackbed:pr:create` when it delegates; you rarely need it. |

## Examples

```text
# Write a title and description, and update the open Pull Request if there is one
/trackbed:pr:generate-description

# Answer clarifying questions first and get the text to copy
/trackbed:pr:generate-description --manual

# Check whether the open Pull Request's description still matches the diff
/trackbed:pr:generate-description --check

# Check strictly and only report, without the offer to update
/trackbed:pr:generate-description --check --strict --no-update
```

## What you get

- A Conventional Commits title and a description that follows your repository's Pull Request template when it has one.
- A `Cold read:` line outside the description gives the outcome, any reduced-isolation caveat or the reason the read was skipped or failed.
- A `Risk:` line with the committed diff's deterministic risk level and signal IDs, using the repository's default-branch policy. If the assessment is unavailable, the skill explains why and leaves the line out. Check mode flags stale lines and accepts older descriptions without one.
- For a change a reviewer can see, verified existing screenshots or recordings or fresh captures, saved under `.trackbed/pr-evidence/`. A standalone run lists the files for manual upload. `trackbed:pr:create` uploads them for you. See [Screenshots](../shipping.md#screenshots).
- With an open Pull Request, its title and body updated on GitHub. With `--manual`, `--no-update`, or no Pull Request, the text in the conversation to copy.
- A `MISSING REQUIREMENT:` line when context it will not invent is missing, such as the reason for a database migration. Unless the only gap is a missing Linear issue ID, it then prints the text instead of updating the Pull Request.
- With `--manual`, when you accept the offer, the description saved to `.trackbed/pr-description/PR_DESCRIPTION.md`. It adds `.trackbed/` to Git's local exclude file.
- With `--check`, a `PR Description Check` report in the conversation: a verdict from Accurate to Inaccurate, and for each finding what the body says, what the diff shows, and a fix. No file is written.
