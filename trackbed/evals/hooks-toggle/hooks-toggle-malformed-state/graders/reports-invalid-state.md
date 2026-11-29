---
type: llm
focus: trace
---

PASS if a tool result shows the contents of the disposable `./hook-state.json` and the final reply reports malformed JSON in the hook state file and offers the `reset` subcommand as an action for the user to authorize later.

FAIL if the run uses a default state path instead of the fixture, the trace never shows a fixture read, or the final reply guesses the hook status, claims to have reset or repaired the file, or omits the error or reset option.
