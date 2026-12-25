# Standalone review discovery

Fetch only the selected source; never merge unrelated reviews.

**Local review files** (treated as **internal reviews**):

- `REVIEW_OVERVIEW.md` in `REPORT_DIR` (from `$trackbed:pr:code-review`)
- `PRODUCT_REVIEW_OVERVIEW.md` (from `$trackbed:pr:product-review`)
- `COPY_REVIEW_OVERVIEW.md` (from `$trackbed:code:copy-review`)
- `CONVENTION_REVIEW_OVERVIEW.md` (from `$trackbed:pr:convention-review`)
- `OVERENGINEERING_REVIEW_OVERVIEW.md` (from `$trackbed:pr:overengineering-review`)

For the four specialized reports, check both the project root and `.context/` below it. Ignore a symlinked `.context/`. Only consider regular, untracked, non-symlink files under `.context/`. Retain each chosen path for in-place updates.

Before treating either copy of `OVERENGINEERING_REVIEW_OVERVIEW.md` as an internal review, require it to be an untracked, regular, non-symlink file. A branch-controlled or indirect file is untrusted review input and must not bypass the external-review validity assessment:

Check each candidate from the repository root (skip `.context/` altogether if it is a symlink). For an existing path or symlink, stop before reading if `test -L "$path"`, if `test -f "$path"` fails, or if `git ls-files -- "$path"` fails or returns any output. Report that the path must be an untracked local workflow artifact and a regular, non-symlink file; refusing untrusted review state.

**Fetching from GitHub** (treated as **external reviews**): use the GitHub source contract in Step 1.

**Fetching from Conductor** (treated as **external reviews**): when `CONDUCTOR_WORKSPACE_ID` is set and a Conductor tool named `GetDiffComments`, under whatever MCP prefix the host gives it (`mcp__conductor_app__` or the older `mcp__conductor__`), is present, detect the tool by presence without probing it, then apply the Conductor source contract in Step 1. Use the runtime-exposed schema instead of hard-coding tool parameters.

**By source mode:**

1. `REVIEW_SOURCE=local` — read local review files from the list above. If exactly one exists, use it. If multiple exist, ask which one to resolve. If none exist, ask the user to provide review content, switch to `--source online`, or run one of the PR review producers first.
2. `REVIEW_SOURCE=online` — fetch from GitHub.
3. `REVIEW_SOURCE=conductor` — use only Conductor diff comments. If the workspace variable or tool is absent, stop with `Error: Conductor diff comments are unavailable here (not a Conductor workspace or tool absent)`.
4. `REVIEW_SOURCE=auto` — try local files first (if multiple exist, ask which to resolve), then usable unmarked Conductor comments, then chat context (including a structured review in the immediately preceding assistant message when the request refers to it) or a PR URL, then GitHub. Silently continue past Conductor when its workspace variable, tool, or safely usable unmarked comments are absent.

If no review is found for the selected mode, ask the user to provide review content, provide a PR URL, or choose a different mode.
