# Audit Hand-Off

Use this contract as the last step of an audit skill that leaves the user with findings to fix. It answers the question that usually comes next, how many Pull Requests the fixes need, and moves the work out of the audit's session. The adopting `SKILL.md` names this file, the units to group, and where the report is.

Skip it when another skill invoked the audit, or when no actionable finding remains.

## Group the Findings into Pull Requests

After the audit's summary, print one proposed grouping of every actionable finding. Leave out observations and items the report filtered.

- Use the fewest Pull Requests that a reviewer can each judge alone. Put findings together when one fix removes them or when they change the same module for the same reason.
- Give a behavior change, a data migration, a security fix, and a codemod or other batch rewrite its own Pull Request.
- Order them so that each one builds only on those before it.
- When everything fits in one Pull Request, say so in one sentence instead of printing a list.

```
Proposed Pull Requests: {N}
1. {title} — {finding IDs} — {small | medium | large}
2. {title} — {finding IDs} — {small | medium | large}, after 1
```

With more than eight, list the first eight and end with one line that gives the number of Pull Requests and findings left. This is a proposal from the audit's evidence. The breakdown skills check it against the code before anyone builds from it.

## Move the Work to a New Session

By now the session holds everything the audit read, and each later turn pays for that again. Recommend a new session in the same workspace, where the report file is still on disk, and print only the commands that fit:

- **One Pull Request with small fixes:** `Fix {finding IDs} from {absolute report path}`
- **Several Pull Requests, planned locally:** `$trackbed:code:breakdown-findings {absolute report path}`
- **Several Pull Requests, tracked in Linear:** `$trackbed:linear:breakdown-findings {absolute report path}`

Shell-quote the report path in every command, so a path with spaces stays one argument.

When the audit returned its report inline, a new session cannot see it. Offer to save the report to a file first, and write it only after the user agrees.

Then stop. Printing a command is not permission to run it.

## If the User Asks for the Fixes Here

The user's choice wins. Mention once that a new session costs less, then do the work without asking again.

- Work from the finding blocks in the report, not from what you remember of the scan.
- Do the fixes yourself unless they split into parts that touch different files. When you do launch agents, give each file one owner.
- Start each agent new, with a written brief: its finding blocks, the files it owns, and the checks to run. Never fork this conversation for it, because a fork carries the whole audit into every turn it takes. On Codex, use `fork_turns="none"`.
- Copy this rule into each brief: `Keep every wait under four minutes. Start a longer check in the background and poll its log with calls that each return within 240 seconds.` A subagent's prompt cache expires after five minutes without a model call, and the next call then pays to write its whole context again.
