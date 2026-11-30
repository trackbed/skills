# code:rebuild-assessment

Use it when you are weighing a rewrite, a modernization, or leaving things as they are. It asks whether the product would be built the same way if you started today, and answers with a recommendation to keep, refactor, or rebuild. It reads the repository and its Git history, researches each implementation decision on the public web, and writes one report file. It changes no code and decides nothing for you. For a ranked list of defects in the code as it stands, use `trackbed:code:refactor-opportunities` with `--ranked`; for a version upgrade, use `trackbed:code:migrate`.

## Before you run it

- **Web research.** The full assessment needs web search and page access. Without them, the skill pauses after reading the repository. Ask it to continue with repository evidence to get provisional verdicts for decisions the code, tests, and history can answer.
- **Search queries leave your machine.** They are written in generic technical terms and never include your product's name, customer names, internal hostnames, code, or secrets. Names and versions of public dependencies are included.
- **Tell it your constraints.** Team size, deadlines, compliance duties, and platforms that must stay change the answer. State them in the same message. Anything you leave out is assumed, and the report lists each assumption with what changes if it is wrong.
- **Expect a long run.** Every decision that most of the code depends on is researched in full, and research agents run in parallel where the host allows.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[focus]` | A product area (`billing`), a path (`services/api`), or a subsystem name. Without it, the whole product is assessed. |

## Options

| Option | Effect |
| --- | --- |
| `--output <path>` | Write the report to this path instead of the default `REBUILD_ASSESSMENT.md`. A path outside the working tree needs your confirmation. Use a new path or the path to a prior assessment of the same scope. |

## Examples

```text
# Assess the whole product
/trackbed:code:rebuild-assessment

# Assess one area
/trackbed:code:rebuild-assessment billing

# Assess a path and choose where the report goes
/trackbed:code:rebuild-assessment services/api --output docs/assessments/api-rebuild.md
```

## What you get

- `REBUILD_ASSESSMENT.md` in the repository root, or in the workspace's Git-ignored `.context/` folder in Conductor. A rerun of the same scope can replace its prior assessment and reports what changed. If that path holds an assessment of another scope, the skill asks for a different path.
- **The recommendation first:** keep, refactor, or rebuild, with its confidence, the decisions that weigh most on it, the first moves, and the events that would change it. When missing evidence could change the recommendation, the report says `Undecided` and names what would settle it. When subsystems differ, each gets its own assessment.
- **The three options compared** on fit with today's practice, maintainability, security, performance, complexity, and the cost and risk of getting there. A rebuild is recommended only when it clears four conditions, one of which is an inventory of the fixes and edge cases that exist only in the current code.
- **A requirements ledger** numbered from `REQ-001`: what the product must do for the people and systems outside it, stated without naming a technology.
- **A decision ledger** numbered from `DEC-001`: each implementation decision, whether it would be made the same way today, and a verdict of `keep`, `simplify`, `remove`, or `redesign`. A decision the research did not reach is listed as `not assessed`.
- **A justification** for each verdict, including a compact entry for local `keep` decisions with code evidence, sources, and the strongest alternative. Full justifications also cover the origin, trade-offs, cost, and evidence against the verdict.
- **Research coverage and a source log:** how many decisions were researched, and every source with its type, its date, and the day it was read. A claim about the present state rests on a source from the last twelve months or on a live page such as a release list.

In the conversation you get the recommendation in one sentence, the three decisions behind it, the first move, a one-line research count, and the report path.

The report is a working file. Record the course you choose with `trackbed:docs:adr`, or ask for a decision document to record a choice per verdict with `trackbed:visual:decisions`.
