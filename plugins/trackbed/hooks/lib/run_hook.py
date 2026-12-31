#!/usr/bin/env python3
"""Entry point of the Python hook runtime: `run_hook.py <hook-name>`.

Hook scripts start it with `python3 -I -S -B`, so neither `PYTHONPATH`, the user's
site-packages, nor the current directory can supply a module. Isolated mode
also leaves this script's directory off `sys.path`, so the entry point adds it
back to import the `hook_runtime` package installed next to it. The `-B` flag
keeps imports from writing bytecode into the plugin directory.

See README.md#python-hook-runtime for the package responsibility map.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hook_runtime.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
