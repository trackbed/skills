"""Local worktree checks shared by the author queue and batch rebase."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from git_operations import git_operations  # noqa: E402
from hidden_edits import has_hidden_edits  # noqa: E402
from review_process import run, tail  # noqa: E402

LOCAL_TIMEOUT = 30


def location_reason(path: str) -> str | None:
    """Exclude unavailable and isolated worktrees without network access."""
    if not os.path.isdir(path):
        return "worktree unavailable"
    if "/.claude/worktrees/" in path:
        return "agent isolation worktree"
    return None


def on_branch(path: str, branch: str) -> bool:
    """Compare the full ref because a tag can make a short branch name ambiguous."""
    result = run(["git", "-C", path, "symbolic-ref", "--quiet", "HEAD"], LOCAL_TIMEOUT)
    if result.returncode not in (0, 1):  # 1 means HEAD is detached.
        raise ValueError(f"git symbolic-ref failed: {tail(result.stderr) or f'exit {result.returncode}'}")
    return result.returncode == 0 and result.stdout == os.fsencode(f"refs/heads/{branch}\n")


class OperationCheckError(ValueError):
    """Batch rebase reports operation inspection failures separately."""


def local_worktree_reason(path: str, branch: str) -> str | None:
    """Inspect the checkout after location_reason succeeds. Failed Git queries raise ValueError."""
    if not on_branch(path, branch):
        return "worktree unavailable"
    try:
        if git_operations(Path(path)):
            return "operation in progress"
    except ValueError as error:
        raise OperationCheckError(str(error)) from error
    status = run(
        ["git", "-C", path, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"],
        LOCAL_TIMEOUT,
    )
    if status.returncode != 0:
        raise ValueError(f"git status failed: {tail(status.stderr) or f'exit {status.returncode}'}")
    if status.stdout or has_hidden_edits(Path(path)):
        return "dirty worktree"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("branch", nargs="?", help="omit for the location check alone")
    args = parser.parse_args()
    try:
        reason = location_reason(args.path)
        if reason is None and args.branch is not None:
            reason = local_worktree_reason(args.path, args.branch)
    except ValueError as error:
        print(error, file=sys.stderr)
        print("operation check failed" if isinstance(error, OperationCheckError) else "worktree unavailable")
        return 2
    if reason:
        print(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
