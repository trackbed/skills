# A Startup Hook Reports Missing Tools, Through the Model in Conductor

- Status: PROPOSED
- Date: 2026-12-22
- Deciders: repository maintainer (pending)

## Context

Hooks fail open, so a missing tool turns parts of the plugin off without a word. On the maintainer's Mac, Node.js was not on the `PATH`. Of 137 chats on 21-22 December 2026, 82 hit a "node not found" error, no skill usage was recorded, and 11 of the 21 chats that ran `trackbed:pr:code-review` could not record completion. `/trackbed:setup` reports the gap, but only when someone runs it.

`update-check` shows notices through a synchronous hook's `systemMessage`, and its [decision record](2026-10-28-plugin-update-notices.md) rejects model context because it costs tokens in every session and invites the model to act. Nearly all of the maintainer's sessions run in Conductor, so what Conductor displays decides whether a notice works.

Checked on 2026-12-22 with Conductor 0.107.1 and its bundled Claude Code 2.1.354:

- Over the Agent SDK stream, a `SessionStart` hook's `systemMessage` arrives only inside a `hook_response` event. Conductor's code classes that event as inert, and its transcript filter has no case that displays it.
- A `UserPromptSubmit` hook's `systemMessage` arrives as an `informational` event. Conductor's app code has no handler for that type.
- With the notice in `additionalContext`, Haiku and Opus each finished a small task first, then ended the reply with the warning, and neither installed anything.

The first two points come from reading Conductor's bundled code and the event stream, not from watching its window.

## Decision

Ship a separate `tool-check` hook on `SessionStart` with the `startup` matcher.

- At most once a day for each set of tool locations, it runs the setup skill's `check-environment.sh --required --json`. Apps can start sessions with different `PATH`s, so one shared time would let a terminal that has every tool hide the warning in Conductor. The locations are compared instead of the `PATH`, which can differ between sessions without moving a tool. That script stays the only list of required tools, minimum versions, effects, and install hints.
- When a required tool is missing, too old, or broken, it returns a `systemMessage`. When every tool works, it returns `{}`.
- When `CONDUCTOR_WORKSPACE_PATH` is set, it also returns `additionalContext` that asks the model to end its final message with the warning and not to install anything unless asked.
- It records the check before running it, stops the checker after five seconds, holds the same kind of lock as `update-check`, supports the hook toggle, and fails open. It never installs anything.

This narrows the rejection of model context for this hook only. The context is sent at most once a day for each set of tool locations, only in Conductor, and only while a required tool is unusable. `update-check` is unchanged.

## Alternatives and consequences

- **`systemMessage` only.** Conductor would hide it, which repeats the problem.
- **Extend `update-check`.** One process fewer at startup, but one toggle would control two unrelated notices, and that hook promises never to add model context.
- **A desktop notification.** It needs platform-specific commands and can appear while the user is in another app.
- **Check in every session.** The full required check takes about 0.4 seconds, and the warning would repeat in every chat.
- **Warn when a hook or skill first needs the tool.** Each one would need its own message, and the warning would arrive in the middle of a task.

The model can still leave the warning out, and in a chat that another agent started, the warning goes to that agent. Either way the next notice comes a day later. The hook sees the `PATH` of the app that started the session, which can lack a tool the user's terminal has; the notice says so. Without Python the hook cannot run, but the safety hooks then block Bash commands with their own message. Codex inside Conductor was not tested.

If Conductor starts to display hook messages, remove the context and keep the `systemMessage`.
