# product:review

Walk the main flows of a running app to find problems with navigation, trust, consistency, and copy, including problems that predate your changes. This audit is experimental. To focus on problems caused by your edits, use [`trackbed:pr:product-review`](pr-product-review.md).

**What this changes:** Uses a browser and writes `PRODUCT_AUDIT_OVERVIEW.md` by default. Use `--inline` to skip the report file. The audit leaves code untouched and avoids destructive or irreversible actions in the app.

## Before you run it

- Start the app and check that you can reach it. If `auto` finds no running server, the audit stops.
- Connect a browser tool that `trackbed:browse` supports, such as [Claude in Chrome](../mcp-servers.md#claude-in-chrome), [Chrome DevTools](../mcp-servers.md#chrome-devtools), or [Playwright](../mcp-servers.md#playwright). The audit stops without browser access. In Conductor, use a local workspace.
- If the app needs a login, sign in in that browser first.

## Arguments

| Argument | Meaning |
| --- | --- |
| `<url\|auto>` | Required. The `http://` or `https://` address to review, or `auto` to find a running local dev server. With several servers running, the skill asks which one. |

## Options

| Option | Effect |
| --- | --- |
| `--flows <flow1,flow2,...>` | Review only these flows, as a comma-separated list such as `onboarding,settings,billing`. Without it, the skill picks 5 to 8 key flows from the navigation. |
| `--focus <dimension>` | Emphasize one dimension: `navigation` (or `ia`), `discoverability`, `onboarding`, `consistency`, `dead-ends`, `friction`, `trust-safety`, or `copy`. The others are still checked. |
| `--inline` | Reply in the conversation without creating or updating the report file. Cannot be combined with `--visual`. |
| `--visual` | Also write `PRODUCT_AUDIT_OVERVIEW.html`, an interactive page of the same report. See [Visual Reports](../visual-reports.md). |

## Examples

```text
# Review the app on the local dev server the skill finds
/trackbed:product:review auto

# Review two flows with extra attention to trust and safety
/trackbed:product:review http://localhost:4200 --flows checkout,payment --focus trust-safety

# Review a staging site and reply in the conversation
/trackbed:product:review https://staging.example.com --inline
```

## What you get

- `PRODUCT_AUDIT_OVERVIEW.md` in Git-ignored `.context/` in a Conductor workspace, or in the project root elsewhere. It includes a summary, the flows reviewed, findings numbered from `PROD-001` and grouped as Critical, Important, and Suggestion, patterns across flows, strengths, and recommended actions ordered by effort.
- When an earlier `PRODUCT_AUDIT_OVERVIEW.md` exists in either location, findings it already reported are listed separately and the ones that are gone are marked resolved. Runs with `--inline` do not feed this comparison.
- A closing message with the number of flows reviewed and the count of critical, important, and suggestion findings.

The report is a working file. Do not commit it; `trackbed:workflow:cleanup-artifacts` removes it.
