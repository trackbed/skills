"""Detect unfinished Git operations in the selected worktree."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from review_process import run_bounded, tail  # noqa: E402

REF_MARKERS = {
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
}
OPERATION_MARKERS = {
    **REF_MARKERS,
    "MERGE_HEAD": "merge",
    "rebase-merge": "rebase",
    "rebase-apply": "rebase",
    "rebase-apply/applying": "am",
    "BISECT_START": "bisect",
    "BISECT_LOG": "bisect",
    "sequencer": "sequencer",
}


def _git_query(worktree: Path, *args: str, allowed: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[bytes]:
    command = ["git", *args]
    try:
        result = run_bounded(
            command,
            cwd=worktree,
            env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"),
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"{' '.join(command[:3])} could not run: {error}") from error
    if result.returncode not in allowed:
        raise ValueError(f"{' '.join(command[:3])} failed: {tail(result.stderr) or f'exit {result.returncode}'}")
    return result


def git_operations(worktree: Path) -> list[str]:
    """Return sorted operation names or raise ValueError if Git state cannot be checked."""
    query = [part for marker in OPERATION_MARKERS for part in ("--git-path", marker)]
    result = _git_query(worktree, "rev-parse", *query, "--show-ref-format")
    *paths, ref_format = result.stdout.removesuffix(b"\n").split(b"\n")
    if len(paths) != len(OPERATION_MARKERS) or not all(paths):
        raise ValueError("git rev-parse --git-path returned unexpected paths.")
    present = set()
    for index, marker in enumerate(OPERATION_MARKERS):
        try:
            (worktree / os.fsdecode(paths[index])).lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as error:
            raise ValueError(f"Could not inspect Git operation marker {marker}: {error.strerror}") from error
        present.add(marker)
    # Older Git echoes --show-ref-format. It only supports loose operation markers.
    if ref_format == b"reftable":
        for marker in REF_MARKERS:
            if _git_query(worktree, "show-ref", "--exists", marker, allowed=(0, 2)).returncode == 0:
                present.add(marker)
    if "rebase-apply/applying" in present:
        present.discard("rebase-apply")
    return sorted({OPERATION_MARKERS[marker] for marker in present})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worktree", nargs="?", default=Path.cwd(), type=Path)
    args = parser.parse_args()
    try:
        operations = git_operations(args.worktree)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if operations:
        print(f"Git operation in progress ({', '.join(operations)}). Finish or abort it first.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
