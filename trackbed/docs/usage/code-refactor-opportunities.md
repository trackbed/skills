# code:refactor-opportunities

Find worthwhile refactors across the repository, a branch, or one path. Use `--for` to focus on changes that would help a planned feature, or `--ranked` for the biggest weaknesses.

**What this changes:** Writes a prioritized report. Does not edit code. To make changes, use `trackbed:code:refactor-pass`.

## Arguments

| Argument | Meaning |
| --- | --- |
| `full` | Scan all source directories. This is the default. |
| `pr` | Scan what the current branch changed against its base branch, including uncommitted and untracked files. Only problems the changes caused are reported. |
| `path <file-or-folder>` | Scan only this file, folder, or glob. |
| `feature <name>` | Find the feature's code, tests, routes, schemas, and docs, then scan those. |

## Options

| Option | Effect |
| --- | --- |
| `--subagent-model <model>` | Run the scan agents, and the `--ranked` reviewers, on this model: a model class, a model ID, or `inherit`. See [Reviewer Models](../review.md#reviewer-models). |
| `--for <spec-file \| description>` | Report only the refactors that would make a change you are about to build easier. Name the change as a spec, plan, or issue file or a quoted description; it cannot be combined with `pr` or `--ranked`. |
| `--ranked` | Rank the biggest maintainability, readability, and correctness weaknesses into `CODEBASE_WEAKNESS_REPORT.md` instead. It launches nine research reviewers and a challenge reviewer, does not accept `pr`, and runs only when you ask for it yourself. |
| `--solo` | With `--ranked`, do the audit in the main conversation and launch no reviewers. This costs less and covers less. |
| `--output <path>` | With `--ranked`, write the report to this path instead of the default `CODEBASE_WEAKNESS_REPORT.md`. |
| `--max-findings N` | With `--ranked`, cap the ranked findings in the report. The default is 20. |
| `--base <ref>` | With `pr`, compare against `<ref>` instead of the detected base branch. With `--ranked`, read change history from this commit; the scanned files stay the same. |
| `--visual` | Also write `REFACTOR_OPPORTUNITIES_OVERVIEW.html`, an interactive page of the same report; with `--ranked`, `CODEBASE_WEAKNESS_REPORT.html`. Without `--ranked`, the page leads with the fixes in recommended order, and you accept or dismiss whole fixes. See [Visual Reports](../visual-reports.md). |

## Examples

```text
# Scan the whole codebase
/trackbed:code:refactor-opportunities

# Scan only what the current branch changed
/trackbed:code:refactor-opportunities pr

# Find the refactors that would make a planned change easier
/trackbed:code:refactor-opportunities --for docs/specs/csv-invoice-export.md

# Rank the ten biggest weaknesses under one folder
/trackbed:code:refactor-opportunities path src/billing --ranked --max-findings 10
```

## What you get

- `REFACTOR_OPPORTUNITIES_OVERVIEW.md` in Git-ignored `.context/` in a Conductor workspace, or in the project root elsewhere. The report replaces the previous scan at that path. After the Executive Summary, one Fixes section lists the fixes in recommended order. Each entry has an ID (`FIX-1`, `FIX-2`, and so on) and names the fix, the findings (`RO-001`, `RO-002`, and so on) it removes, its edit size including call sites, and whether it is an automation candidate. Ungrouped findings get their own fix entry. Severity tables follow as reference, with locations and individual suggested fixes.
- With `--ranked`, `CODEBASE_WEAKNESS_REPORT.md` instead, with findings `WA-001`, `WA-002`, and so on in rank order.
- A summary with the findings by severity, the top three fixes, and the refactor to start with, plus an `Agents launched: N` line.

When history is available, coupling findings also check whether a stable, widely imported production module imports a frequently changed detail. Each dependency-direction finding includes both modules' commit counts for the same history window and the stable module's direct importer count. Tests and test helpers are excluded as the stable side. With `--for`, imports involving the planned change's files come first.

A small, cohesive path or feature usually takes one pass over all applicable categories. Independent modules and explicit parallel requests use separate reviewers when available. Bounded scans check the decision index, unindexed records and relevant decisions (including rejected alternatives); full, ranked and governance scans read all accepted decisions.

Outside `pr` scope, the scan first runs a helper that outlines the scanned files and maps their imports. It keeps each file's declarations without bodies, summarizes each folder's files, lines, importers, imports, and commits, and lists import cycles and ranked dependency-direction leads for the scan agents to confirm in the code. It reads TypeScript, JavaScript, and Python and skips other files; when it reads no file or fails, the scan continues without it. In path and feature scopes, importer counts cover only the scanned files.

The run then groups the fixes into proposed Pull Requests, prints a command to start them in a new session, and asks which Pull Request or single item you want to take forward. A new session costs less because it does not carry everything the scan read. It offers `trackbed:code:refactor-pass` for a narrow fix, `trackbed:code:refactor-pass --dedupe` for duplicated logic, and `trackbed:code:breakdown-findings` or `trackbed:linear:breakdown-findings` to schedule the item.
