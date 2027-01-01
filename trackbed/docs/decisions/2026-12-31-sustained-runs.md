# Hold a Session to a Time Budget With a Ledger and a Stop Hook

- Status: PROPOSED
- Date: 2026-12-31
- Deciders: repository maintainer (the skill was requested; the design choices below were made while building it)
- Decision review: 2027-03-31

## Context

The maintainer started 39 investigations in separate Conductor cloud workspaces with GPT-6.3 Astra at Extra High effort. Each prompt asked for 12 hours of active work with a phased plan. The runs lasted 20 to 42 minutes, with a median of 26. Together they used 18.5 of 468 hours. All 39 ended normally with a finished answer, and no timeout was confirmed.

So the agents were not cut off. Each one decided that it was done. The prompts already stated the duration, the phases, and what to do with spare time, so stronger wording addresses a cause that wording had already failed to fix.

Checked on 2026-12-31:

- The [Claude Code hook reference](https://code.claude.com/docs/en/hooks) lets a `Stop` hook return `decision: "block"` with a `reason`, and the turn continues. After eight refusals without a tool call, Claude Code ends the turn anyway. The hook does not run after a user interrupt or an API error.
- The [Codex hook reference](https://learn.chatgpt.com/docs/hooks) has the same event and response, and passes the reason to the model as a new user prompt. It documents no limit on refusals. Codex skips a plugin's hooks until the user trusts them.
- In a live Claude Code 2.1.358 session with Haiku, told to end its turn at once, this hook refused three stops in a 10-minute run and then let the turn end. No live Codex session was tested.
- Claude Code sets `CLAUDE_CODE_SESSION_ID` for shell commands. The Codex 0.180.0 binary contains `CODEX_THREAD_ID`.

## Decision

1. **A user-only skill.** `trackbed:workflow:sustain-work <duration> <assignment>` spends hours of the user's usage limit, so only the user starts it. It works in the current session and starts no other agent.
2. **A script owns the clock and the ledger.** `run.py` takes every time from the system clock and writes the backlog, evidence, waits, discovery passes, and checkpoints to `.context/sustained-runs/`. The model never supplies a time. The directory ignores itself in Git.
3. **Finishing early needs a cause.** Below 95% of the budget, `finish` accepts only `exhausted`, `blocked`, `limit`, or `user`. `exhausted` requires no open item, a closed item in each of seven stages, and three discovery passes in a row, from different angles, that found nothing.
4. **A Stop hook refuses early endings.** `sustained-run` acts only for a session recorded as the run's owner.
5. **The hook gives up.** It stops refusing after three refusals in a row without ledger progress, and after three once the budget is used. A checkpoint does not count as progress. If it cannot save its count, it does not refuse.
6. **The hook's message holds no ledger text.** Codex treats it as a user message, so repeating text that came from a source would turn that text into an instruction.
7. **Time is reported by kind.** Blocked and interrupted time does not use the budget. Automated time does, and is shown separately. `worked` is described as time the run was open. No host reports a crash, so a long silence counts as interrupted: the helper refuses other changes until `resume` records the gap. This can undercount long work that recorded nothing, which is the safer error.
8. **Supervision stays outside.** `status` prints `needs_resume`, and `--resume` is safe to repeat, so a loop, a scheduler, or another Conductor chat can drive it. The skill describes these and starts none.

## Consequences

- An agent can no longer end a run only because its draft looks complete, where the host runs the hook. Instructions alone still decide the rest.
- A model can satisfy the gates with false entries. The ledger makes that visible but does not prevent it. No layer measures whether the work was good.
- Every turn that ends in any session now starts one short Python process.
- The effect on real 12-hour runs is unmeasured. Before accepting this record, repeat some of the 39 prompts with the skill and compare worked time, refused stops, and what changed after the first draft. Include a Codex cloud workspace, because whether the hook loads and is trusted there is unknown.

## Alternatives Considered

### Instructions only

Rejected as the only layer. The 39 prompts were a test of it.

### Use the host's `/goal`

Not enough alone. In Claude Code a model judges the goal from the conversation, without running commands, so a claimed duration can satisfy it. Neither host documents a time budget for goals, and only the user is documented as able to set one. A user can still set one beside this skill.

### Declare the Stop hook in the skill's frontmatter

Rejected. Claude Code would run it only after the skill is invoked, which is attractive, but it removes such hooks when the conversation is left with `/resume`, and Codex takes hooks from the plugin's `hooks.json`.

### Refuse without a limit

Rejected. A stuck agent would spend the user's budget on empty turns.

### Ship a supervisor that restarts sessions

Deferred. It would start unattended, paid sessions, and each host needs its own way to find, resume, and authorize one. The 39 runs did not fail that way. Reconsider when `needs_resume` turns up in real runs.
