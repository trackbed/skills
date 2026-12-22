"""Find edits that git status hides because a path is marked assume-unchanged or skip-worktree.

The CLI exits 0 when there are none, 3 when there are some, and 2 with the reason when the check fails.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from review_process import run, tail  # noqa: E402

LOCAL_TIMEOUT = 60


def _git(
    worktree: Path, *args: str, index: Path | None = None, names: bytes | None = None, allowed: tuple[int, ...] = (0,)
) -> subprocess.CompletedProcess[bytes]:
    environment = ["env", f"GIT_INDEX_FILE={index}"] if index else []
    result = run([*environment, "git", "-C", str(worktree), *args], LOCAL_TIMEOUT, input=names)
    if result.returncode not in allowed:
        raise ValueError(f"git {args[0]} failed: {tail(result.stderr) or f'exit {result.returncode}'}")
    return result


def _exists(path: Path) -> bool:
    try:
        path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise ValueError(f"Could not inspect a skip-worktree path: {error.strerror}") from error
    return True


def has_hidden_edits(worktree: Path, *, every_path: bool = False) -> bool:
    """Compare the hidden paths through a copy of the index with their flags cleared.

    Raise ValueError when the paths cannot be compared, so that a caller cannot mistake that for a clean worktree.

    By default only the hidden paths count, and one whose timestamp alone changed counts as edited. With `every_path`,
    a worktree that has hidden paths is compared in full by content. That includes submodule edits which
    `submodule.<name>.ignore` keeps out of git status.
    """
    top_level = _git(worktree, "rev-parse", "--show-toplevel").stdout
    root = Path(os.fsdecode(top_level.removesuffix(b"\n")))
    hidden = []
    for entry in os.fsdecode(_git(root, "ls-files", "-v", "-z").stdout).split("\0"):
        flag, path = entry[:1], entry[2:]
        # An absent skip-worktree path is normal in a sparse checkout.
        if flag == "h" or (flag in ("S", "s") and _exists(root / path)):
            hidden.append(path)
    if not hidden:
        return False
    index = _git(root, "rev-parse", "--path-format=absolute", "--git-path", "index").stdout
    names = b"".join(os.fsencode(path) + b"\0" for path in hidden)
    try:
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch, "index")
            # Keep the timestamp: Git compares content, not only size and time, for a file as new as its index.
            shutil.copy2(os.fsdecode(index.removesuffix(b"\n")), copy)
            for option in ("--no-assume-unchanged", "--no-skip-worktree"):
                _git(root, "update-index", option, "-z", "--stdin", index=copy, names=names)
            command, paths = ("diff", []) if every_path else ("diff-files", hidden)
            options = ("--quiet", "--no-ext-diff", "--ignore-submodules=none", "--")
            return _git(root, command, *options, *paths, index=copy, allowed=(0, 1)).returncode == 1
    except OSError as error:
        raise ValueError(f"Could not copy the Git index: {error.strerror}") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worktree", nargs="?", default=Path.cwd(), type=Path)
    parser.add_argument("--every-path", action="store_true", help="compare the whole worktree if any path is hidden")
    args = parser.parse_args()
    try:
        return 3 if has_hidden_edits(args.worktree, every_path=args.every_path) else 0
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
