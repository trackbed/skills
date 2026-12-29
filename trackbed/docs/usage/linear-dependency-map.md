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

Open the linked page to explore the map. Select an issue to follow its arrows, inspect the readiness evidence and see all its direct links. Search by title, key or owner. Filter the list to startable blockers, any readiness grade or issues in a cycle. The filters leave the counts unchanged. Switch the ranking between three measures.

| Measure | What it tells you |
| --- | --- |
| Direct dependents | How many open team issues this issue explicitly blocks. Arrows point toward the waiting work. |
| Downstream reach | How many distinct open team issues depend on it, directly or through a chain. This is the default ranking. A shared dependent counts once, and a cycle never adds the issue itself. |
| Ready after | How many agent-ready backlog or unstarted issues have this as their final prerequisite. Work with other blockers must still wait. |

For example, if A blocks B and C and both block D, A has two direct dependents and reaches three issues. If only B is agent-ready and has no other prerequisites, completing A would free one issue for an agent.

The suggested starting point is the startable blocker with the most agent-ready issues to free, breaking ties by rank. Unassigned blockers come first. If every startable blocker has an owner or its owner is unknown, the map still suggests one and shows the owner so you can check before starting an agent. A specification can be `agent-ready` and still be waiting. The map also shows `needs-refinement` and `human-only` work, so a missing decision remains visible even if it blocks the entire team.

Choose **Other links** to see parents, children, related issues and duplicates as dashed lines. These links provide context. The diagram shows up to six issues per column. The complete list of direct links is underneath.

Dependencies outside the team can prevent a start but stay out of the ranking. Missing coverage makes the ranking provisional and suppresses recommendations. Rerun for fresh data. Use `trackbed:linear:next` to choose work or `trackbed:linear:backlog-refine` to improve issue descriptions.
