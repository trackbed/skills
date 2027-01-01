# What Can and Cannot Be Guaranteed

Three layers keep a run going. Each covers failures the one before it cannot.

| Layer | Handles | Cannot handle |
| --- | --- | --- |
| Instructions in this skill | Choosing deeper work, honest reporting | A model that decides it is done. Instructions alone do not enforce a duration. |
| `sustained-run` Stop hook and the helper | The agent ending its turn, or closing the run, with budget left | Anything that ends the session itself, and whether the added work is good |
| A supervisor outside the session | Crashes, a closed app, usage limits, a sleeping computer, a released run | Work the account, budget, or host no longer allows |

## When the hook does not hold the run

- The host has not loaded or trusted it. Codex skips a plugin's hooks until the user reviews and trusts them. The hook can also be switched off with `trackbed:hooks:toggle`.
- The user interrupts, or the turn ends on an API error or usage limit. Hosts do not run Stop hooks then.
- Three refused stops in a row brought no ledger progress. The hook then lets the turn end instead of looping, and `status` shows `needs_resume`.
- The run is waiting: a `blocked` wait, or an `automated` wait while the host reports a background task that will wake the session.

## When the helper assumes the session stopped

No host reports a crash, so the helper goes by silence: no ledger command and no Stop hook activity for twice the checkpoint interval, which is 30 minutes to 2 hours depending on the budget. The limit is twice as long while the host waits for a background task, and 10 minutes once the hook has let the turn end. After that, `status` shows `needs_resume`, and every command that changes the run is refused until `resume` records the gap as interrupted. Work that recorded nothing for that long is counted as interrupted too. A `blocked` wait has no limit.

## How to tell that the hook runs

`early_stops_refused` above zero is the only proof that the hook runs in this session. Until then, call enforcement unconfirmed.

## What to tell the user at the start

Say in one or two sentences that the hook holds the run against an early finish if the host runs it, that a crash, closed app, or usage limit still ends it, and that `--resume` continues it. For budgets over two hours, or when the user will be away, add the matching supervisor below. Never start one yourself: it spends the user's budget unattended, so the user sets it up.

## Supervisors

Each one sends the resume command, `/trackbed:workflow-sustain-work --resume` in Claude Code (the hyphenated form also works in relayed messages) or `$trackbed:workflow:sustain-work --resume` in Codex. That is safe to repeat: it continues this session's active run, and once that run is finished it only reports it. It takes over another session's run only when this session never had one, or when `--resume` names the run.

- **Claude Code, same session:** `/loop 30m /trackbed:workflow-sustain-work --resume`. It fires only while the session is open and idle.
- **Conductor:** a second chat can check the workspace and message the idle chat. The user has to ask that chat to do it.
- **A scheduler on the user's machine:** run `python3 <run.py> status` in the project. When `needs_resume` is true, resume the session with `claude -p --resume <session-id> "<resume command>"` or `codex exec resume <session-id> "<resume command>"`. Resumed sessions keep their own permission settings, so a step that needs approval still stops.

No layer proves that the time was well spent. Judge that from the closed items, their evidence, and what changed after the first draft.
