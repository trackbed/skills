# hooks:toggle

Inspect or change which Trackbed hooks run.

**What this changes:** `status` only reads. Enabling, disabling, or resetting hooks changes the hook state file outside the plugin by default, so choices survive upgrades.

## Arguments

| Argument | Meaning |
| --- | --- |
| `status` | List every hook and whether it is enabled. |
| `reset` | Enable every hook again. |
| `<hook-name>` | The hook to change: `block-rm-rf`, `confirm-review-responses`, `guard-pr-create`, `skill-usage-stats`, `conductor-slash-command`, `auto-format`, `sustained-run`, `tool-check`, or `update-check`. With nothing after the name, the hook flips to the opposite state. |
| `[enable\|disable]` | After a hook name, turn that hook on or off instead of flipping it. |

## Examples

```text
# List every hook and whether it is enabled
/trackbed:hooks:toggle status

# Turn off automatic formatting after edits
/trackbed:hooks:toggle auto-format disable

# Flip a hook to the opposite state
/trackbed:hooks:toggle update-check

# Turn every hook back on
/trackbed:hooks:toggle reset
```

## What you get

- With `status`, a table of the hooks and their state.
- Otherwise, a confirmation of the change. It is saved in `~/.local/state/trackbed/hook-state.json` by default, under `$XDG_STATE_HOME` when that is set, or in the file `TRACKBED_HOOK_STATE_FILE` names.
- A warning and a confirmation question before the skill disables `block-rm-rf`, `confirm-review-responses`, or `guard-pr-create`. These three are safety guardrails: the first blocks destructive file deletion, the second asks before a commit includes review artifact files, and the third keeps a `--ship` run from opening a Pull Request outside `trackbed:pr:create`.

An unknown hook name stops the run with the list of valid names. The [hook reference](../hooks.md#toggling-hooks) describes what each hook does and where older installs keep their state.
