#!/usr/bin/env python3
"""Shared shell/git parser entry point for safety hooks.

The hooks use `command_safety` directly. This entry point preserves both
standalone forms: `python3 -m git_command_parser <mode> ...` and
`python3 hooks/lib/git_command_parser.py <mode> ...`. Under safe-path mode,
use the module form with the parser directory on `PYTHONPATH`; the direct
script respects the caller's decision to leave its directory off `sys.path`.

See README.md#git-command-parser-mode-contracts for the mode contracts and the
package responsibility map.
"""

from __future__ import annotations

import sys

from command_safety.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
