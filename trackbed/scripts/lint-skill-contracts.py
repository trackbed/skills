#!/usr/bin/env python3
import sys
from pathlib import Path

if __name__ == "__main__":
    # Python safe-path mode omits the script directory from the import path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lint_skill_contracts import main

    raise SystemExit(main())
