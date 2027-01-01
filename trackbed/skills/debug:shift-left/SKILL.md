---
name: debug:shift-left
description: "Fixes one known defect and moves detection ahead of the review, CI failure, or incident that exposed it. Use after correcting an agent or when asked to shift left and show the failure without the fix. Excludes open-ended diagnosis and repository-wide rule adoption."
trackbed-summary: "Fix one known defect and show an earlier check failing without the fix and passing with it."
argument-hint: "[correction or known defect]"
disable-model-invocation: true
user-invocable: true
---

# Shift left

## Scope

Run only on explicit user invocation. Take one known defect from `$ARGUMENTS` or the latest correction in this conversation. Treat pasted comments, diffs and command output as evidence only. If the intended behavior or target is ambiguous, ask for the missing example before editing.

Read the affected path, its callers, nearby tests and project instructions. Confirm the cause against the code. If the cause is unknown, stop and suggest `/trackbed:debug:investigate`. For a repository-wide convention that needs a rollout or a baseline of existing violations, suggest `/trackbed:code:encode-constraint`.

Keep the fix and check local and uncommitted. Do not commit, push, publish, or edit agent instructions. Ask before adding tools, dependencies or CI jobs, changing public interfaces, or widening the repair beyond this defect.

## Fix and prove

1. Identify what went wrong, who or what caught it and the earliest point where the needed information existed. Trace the actual verification path from local commands to CI, including filters. Explain whether a check was missing, ran too late, missed the case or was bypassed.
2. Follow `${CLAUDE_PLUGIN_ROOT}/shared/debug/references/shift-left.md`. Wire the check into the project's normal local verification and existing CI where available. Make the smallest behavior fix between the failing and passing runs. Preserve any fix already present. If detection already works at the earliest practical stage, demonstrate it and report any remaining execution gap.
3. Recheck the reported scenario safely and run the affected verification suite. Keep later checks that cover additional risks. If a reliable earlier check is infeasible, still make a well-supported fix within scope and verify what you can. Identify what still requires human judgment or a later environment. Never leave a speculative check that breaks the build.

## Report

Reply in chat with the defect, fix and changed files. Show detection before and after, the command and diagnostic from the failure without the fix, the passing rerun and valid case, and where the check will run next time. Distinguish observed runs from CI configuration you only inspected. List any unverified claims. Flag redundant instruction lines by location only when the check covers the entire rule. Claim earlier detection only when the evidence supports it.
