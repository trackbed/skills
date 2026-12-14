# code:work-from-plan

Carry out a small implementation plan, pasted checklist, or `PR_PLAN_*.md`. For a reviewed branch or Pull Request, use `trackbed:code:plan-to-pr`.

**What this changes:** Direct work edits the current branch and runs fast checks without publishing. If Linear owns the work, the skill recommends `trackbed:linear:issue-implement` and stops without editing files or switching branches.

## Before you run it

- For direct implementation, the plan describes one bounded task with the files or modules it touches and its completion criteria, and the project has checks the run can find.
- If you have uncommitted changes unrelated to the plan, you are asked before the run works alongside them.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[plan path]` | A Markdown plan file, such as `PR_PLAN_W01A_DEFINE_ERROR_TYPES.md`. |
| `[inline plan]` | The plan as text. A one-line task without acceptance criteria is not enough: the run asks for what is missing before it edits code. With neither argument, you are asked for a plan. |

## Examples

```text
# Carry out a generated plan file on the current branch
/trackbed:code:work-from-plan PR_PLAN_W01A_DEFINE_ERROR_TYPES.md

# Carry out a plan you wrote yourself
/trackbed:code:work-from-plan docs/plans/add-csv-export.md

# Give a short plan inline
/trackbed:code:work-from-plan Rename exportCsv to exportReport in src/export.ts and update its tests. Done when npm test passes.
```

## What you get

- A `PLAN ROUTE:` line with the reason, shown before any edit. `direct` means the run implements the plan. `linear` means Linear owns the task, so you get a command to run yourself without any change to the branch. A citation of a related issue alone does not select that route. `siw` and `recommend-siw` mean the work needs tracking or more planning first; the run recommends the next step and creates no files. `blocked` means something is missing or contradictory, and you are asked one question.
- For a `direct` plan, edits on the current branch that stay inside the plan's scope, checked at the end with `trackbed:verify:run` in its fast mode.
- A closeout: the changes made, each completion criterion as `MET`, `UNMET`, or `UNVERIFIED` with evidence, the plan defaults it assumed for open questions, the checks it ran, what it left untouched, and remaining concerns.
- A `MISSING REQUIREMENT` line and a stop, instead of a guess, when a fact it needs to work safely is absent.
