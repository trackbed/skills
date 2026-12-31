"""Python hook runtime package.

`core` owns what every hook shares: the enabled check against the hook toggle
state, the state and config path lookup, and hook input and output. `cli`
dispatches one hook per process. Each remaining module holds one hook's logic.
See README.md in the parent directory for the responsibility map.

This module imports and re-exports nothing on purpose: the entry point's
`from hook_runtime.cli import main` executes it first, so anything added here
is loaded by every hook, including the ones that do not need it.
"""
