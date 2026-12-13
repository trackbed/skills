# code:audit-practice

Find which habits to change first across eighteen common mistakes in working with coding agents, from excessive reasoning effort to weak checks. For individual rules use `trackbed:code:audit-agent-config`.

**What this changes:** Read-only. Inspects project and user settings and session counts for this repository. The transcript reader returns counts, not text.

## Options

| Option | Effect |
| --- | --- |
| `--recent N` | Use the `N` most recent sessions from the last year, where `N` is 1 to 100. Without it, the audit uses at most 30 sessions from the last 30 days. Cannot be combined with `--no-sessions`. |
| `--no-sessions` | Leave session evidence out. Mistakes that only sessions reveal are reported as UNOBSERVABLE. |

## Examples

```text
# Audit with the default sample: at most 30 sessions from the last 30 days
/trackbed:code:audit-practice

# Use the 60 most recent sessions from the last year
/trackbed:code:audit-practice --recent 60

# Judge from the repository and the configuration only
/trackbed:code:audit-practice --no-sessions
```

## What you get

- An `Agentic Practice Audit` in the conversation and no file.
- `Fix First`: up to three mistakes, each with its evidence, one concrete change, and the skill or setting to go to next.
- `All Checks`: all eighteen mistakes in a table, each with a verdict (LIKELY, POSSIBLE, CLEAR, or UNOBSERVABLE) and one sentence of evidence.
- `Self-Check` questions for the mistakes it could not observe, and `Audit Gaps` for what it could not read.

The report ends with "No files were changed." Applying a fix is a separate request.
