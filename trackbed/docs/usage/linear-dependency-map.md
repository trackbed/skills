# linear:dependency-map

Find the issues holding up the most work, trace what depends on them and see which blocker an agent could tackle first. The map includes open issues across the team, from triage through work in progress.

**What this changes:** Read-only in Linear. It writes a private, offline HTML snapshot under `.context/` and removes its temporary input. It never assigns issues, starts work or publishes the page.

## Before you run it

Connect [Linear MCP](../mcp-servers.md#linear) and have Python 3.9 or later available. Run in the team's repository so the agent can check the inputs and tests that issues refer to. A large team can take time because the skill reads every open issue and its dependencies.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[team]` | Team key, name or ID. Omit it to use the only available team or choose one when prompted. |

## Examples

```text
/trackbed:linear:dependency-map ENG

/trackbed:linear:dependency-map Product Engineering

/trackbed:linear:dependency-map
```

## What you get

Open the linked page to explore the map. Select an issue to follow its arrows, inspect the readiness evidence and see all its direct links. Search by title, key or assignee. Filter by preparation lane, grade or blocking relationships. Filters preserve the team’s counts and ranking order.

- **Autonomous** includes unstarted or backlog work an agent can independently verify once all prerequisites are satisfied.
- **Owner review · manual only** includes work ready to prepare by handoff. The issue shows who must decide, what they review and where to pause. The assignee and decision-maker can differ.
- **Waiting / no new start** keeps blockers, unknowns, triage, work in progress and tasks needing refinement or a person visible. Work already prepared and awaiting owner acceptance appears here even if Linear still shows Backlog or To-do. A blocked issue keeps its grade and any owner pause.

Switch the ranking between three measures.

| Measure | What it tells you |
| --- | --- |
| Direct dependents | How many open team issues this issue explicitly blocks. Arrows point toward the waiting work. |
| Downstream reach | How many distinct open team issues depend on it, directly or through a chain. This is the default ranking. A shared dependent counts once, and a cycle never adds the issue itself. |
| Autonomous after | How many autonomous backlog or unstarted issues have this as their final prerequisite. The detail shows manual dependents separately. |

For example, if A blocks B and C and both block D, A has two direct dependents and reaches three issues. If B is autonomous and C needs owner acceptance before merge, with no other prerequisites, completing A would free one autonomous and one manual issue. D would still wait for both.

The autonomous suggestion prefers unassigned blockers, then the most autonomous issues freed, breaking ties by rank. Check with the assignee or confirm ownership before starting. The map also highlights the highest-ranked blocker ready for manual preparation. Even at rank one, it requires a manual handoff.

Choose **Other links** to see parents, children, related issues and duplicates as dashed lines. These links provide context. The diagram shows up to six issues per column. The complete list of direct links is underneath.

Dependencies outside the team can prevent a start but stay out of the ranking. Missing coverage makes the ranking provisional and suppresses recommendations. Rerun for fresh data. Use `trackbed:linear:next` to choose work or `trackbed:linear:backlog-refine` to improve issue descriptions.
