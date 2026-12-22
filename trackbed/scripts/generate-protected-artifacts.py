#!/usr/bin/env python3
"""Generate the protected artifact patterns read by the hooks and review tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts/lib"))
from atomic_write import atomic_write  # noqa: E402

CATALOG = Path("shared/workflow-artifacts/references/workflow-artifacts.json")
OUTPUT = Path("hooks/confirm-review-artifacts.txt")
HEADER = """# Review artifact files that should trigger commit confirmation.
# One entry per line.
# - Entries use shell-style glob patterns.
# - Basename patterns (no slash): match in any directory.
# - Path patterns (with slash): match exact/suffix relative paths.
"""
VISUAL_HEADER = "# Visual report pages written beside the reports and plans above with --visual."


def render(catalog: Path) -> bytes:
    """Render the protected basenames. Raises ValueError for a duplicate id, path, or pattern."""
    artifacts = json.loads(catalog.read_text(encoding="utf-8"))["artifacts"]
    ids: set[str] = set()
    paths: set[str] = set()
    patterns: set[str] = set()
    reports: list[str] = []
    visual_reports: list[str] = []
    for artifact in artifacts:
        artifact_id = artifact["id"]
        path = artifact["path"]
        if artifact_id in ids or path in paths:
            raise ValueError(f"duplicate artifact id or path: {artifact_id!r}, {path!r}")
        ids.add(artifact_id)
        paths.add(path)

        if not artifact.get("protect_basename"):
            continue
        pattern = path.rsplit("/", 1)[-1]
        if not pattern or pattern != pattern.strip() or "#" in pattern or len(pattern.splitlines()) != 1:
            raise ValueError(f"{artifact_id}: invalid protected pattern: {pattern!r}")
        if pattern in patterns:
            raise ValueError(f"{artifact_id}: duplicate protected pattern: {pattern!r}")
        patterns.add(pattern)
        (visual_reports if pattern.endswith(".html") else reports).append(pattern)

    return "\n".join([HEADER, *reports, "", VISUAL_HEADER, *visual_reports, ""]).encode("utf-8")


def main(argv: list[str] | None = None, *, plugin_root: Path = PLUGIN_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check for drift (default).")
    mode.add_argument("--write", action="store_true", help="Regenerate the protected pattern list.")
    args = parser.parse_args(argv)
    catalog = plugin_root / CATALOG
    output = plugin_root / OUTPUT

    expected = render(catalog)
    if output.is_file() and output.read_bytes() == expected:
        print("Protected artifact patterns are in sync.")
        return 0
    if args.write:
        atomic_write(output, expected, mode="umask")
        print(f"Updated {output}.")
        return 0

    print(f"{output} is out of sync with {catalog}.", file=sys.stderr)
    print("Regenerate with:\n  python3 trackbed/scripts/generate-protected-artifacts.py --write", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
