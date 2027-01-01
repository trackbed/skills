# debug:shift-left

Use this after you catch a mistake and know what went wrong. It fixes the defect and shows how the next developer or agent can catch it sooner. For example, a reviewer who spotted a route missing a permission policy could get a failing local test for every protected route without a policy.

**What this changes:** Edits the working tree and runs checks. It leaves changes uncommitted and keeps agent instructions intact. It asks before adding tools, dependencies or CI jobs, changing public interfaces or expanding the repair.

## Before you run it

If you still need to find the cause, start with [debug:investigate](debug-investigate.md). For a rule you want to enforce across a repository with existing violations, use [code:encode-constraint](code-encode-constraint.md).

## Arguments

Describe one correction or known defect, including where you caught it. With no argument, the skill uses your latest correction in this conversation. You can also point to a fix you already made.

## Examples

```text
/trackbed:debug:shift-left Review caught a missing permission policy on the new export route.

/trackbed:debug:shift-left

/trackbed:debug:shift-left I fixed the off-by-one in pageCount. Only the browser suite caught it.
```

## What you get

- The fix and the earliest reliable check the project can run. When a check already exists, the skill looks for why it missed the mistake.
- A chat summary showing where detection moved, the failing command and diagnostic without the fix, the passing rerun, and a valid case the check accepts.
- Any gaps in that evidence. For example, if the original failure needs a service you cannot run locally, the skill explains what remains unverified.
