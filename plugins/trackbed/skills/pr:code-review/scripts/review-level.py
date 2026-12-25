#!/usr/bin/env python3
# Decision: trackbed/docs/decisions/2026-12-22-risk-scaled-code-review.md
"""Choose the code-review level from the deterministic risk floor of the whole review scope.

A review covers committed, staged, unstaged, and untracked changes, while risk-signals.py reads commits. So this script
measures HEAD, and when the working tree is dirty also a throwaway commit of the index and one of the working tree, and
keeps the highest floor. The commits have no ref, and the real index is never written.

Usage: review-level.py --base REV
Exit codes: 0 success, 1 git or input failure, 2 usage error. A caller must treat a failure as the full level.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
from review_process import noninteractive_environment, run_bounded  # noqa: E402
from risk_classification import TriageError  # noqa: E402
from risk_report import FLOOR_PROFILES, LEVELS, run_risk_report  # noqa: E402

OWN_REPORT = "REVIEW_OVERVIEW.md"
COMMAND_TIMEOUT_SECONDS = 120


def run(root: Path, *command: str, stdin: bytes | None = None, index: Path | None = None) -> bytes:
    env = noninteractive_environment(root)
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = run_bounded(command, timeout=COMMAND_TIMEOUT_SECONDS, cwd=root, env=env, input=stdin)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip() or f"exit {result.returncode}"
        raise TriageError(f"{Path(command[0]).name} failed: {detail}")
    return result.stdout


def text(root: Path, *command: str, index: Path | None = None) -> str:
    return run(root, *command, index=index).decode().strip()


def review_outputs(root: Path) -> list[str]:
    """Return the untracked files that earlier reviews wrote, which are not part of the reviewed scope."""
    untracked = run(root, "git", "ls-files", "--others", "--exclude-standard", "-z")
    script = str(SCRIPTS_DIR / "review-artifact-patterns.sh")
    kept = set(run(root, "bash", script, "--without-visual-pages", stdin=untracked).split(b"\0"))
    names = [name for name in untracked.split(b"\0") if name]
    return [os.fsdecode(name) for name in names if name not in kept or name == OWN_REPORT.encode()]


def scope_commits(root: Path) -> list[str]:
    """Return HEAD plus one unreferenced commit for each different tree in the index and the working tree."""
    head = text(root, "git", "rev-parse", "HEAD")
    if not run(root, "git", "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"):
        return [head]
    with tempfile.TemporaryDirectory() as scratch:
        index = Path(scratch) / "index"
        shutil.copyfile(root / text(root, "git", "rev-parse", "--git-path", "index"), index)
        staged = text(root, "git", "write-tree", index=index)
    excludes = [part for name in review_outputs(root) for part in ("--exclude", name)]
    working = text(root, "bash", str(SCRIPTS_DIR / "worktree-tree-id.sh"), *excludes)
    seen = {text(root, "git", "rev-parse", "HEAD^{tree}")}
    commits = [head]
    for tree in (staged, working):
        if tree not in seen:
            seen.add(tree)
            identity = ("-c", "user.name=trackbed", "-c", "user.email=trackbed@localhost")
            commits.append(text(root, "git", *identity, "commit-tree", tree, "-p", head, "-m", "review scope"))
    return commits


def choose_level(root: Path, base: str) -> dict[str, object]:
    merge_base = text(root, "git", "merge-base", "HEAD", base)
    script = SCRIPTS_DIR / "risk-signals.py"
    reports = [
        run_risk_report(script, merge_base, commit, root=root, timeout=COMMAND_TIMEOUT_SECONDS)
        for commit in scope_commits(root)
    ]
    floor = max((report["floor"] for report in reports), key=LEVELS.index)
    signals = {signal["id"]: None for report in reports for signal in report["signals"]}
    return {"level": FLOOR_PROFILES[floor], "floor": floor, "signals": list(signals)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="review-level.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--base", required=True, help="base the review compares against")
    args = parser.parse_args(argv)
    try:
        root = Path(text(Path.cwd(), "git", "rev-parse", "--show-toplevel"))
        result = choose_level(root, args.base)
    except (OSError, subprocess.TimeoutExpired, TriageError) as error:
        print(f"review-level: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
