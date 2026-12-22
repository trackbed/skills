"""Isolated Git repositories and a stand-in `gh` for tests that run plugin scripts."""

from __future__ import annotations

import atexit
import os
import subprocess
import sys
import tempfile
import unittest
from functools import cache
from pathlib import Path
from unittest import mock

# Tests may point `tempfile` elsewhere, so keep the shared repositories out of a folder that a test deletes.
SYSTEM_TMP = tempfile.gettempdir()


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def isolate(case: unittest.TestCase, fake_gh: str) -> Path:
    """Give the test its own folder, Git configuration, and `fake_gh` as the `gh` on PATH.

    `fake_gh` is a script template whose `{python}` becomes this interpreter. Everything is undone after the test,
    including later changes the test makes to `os.environ` and the working directory.
    """
    workspace = tempfile.TemporaryDirectory()
    case.addCleanup(workspace.cleanup)
    tmp = Path(workspace.name).resolve()
    gh = tmp / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(fake_gh.format(python=sys.executable), encoding="utf-8")
    gh.chmod(0o755)
    global_config = tmp / "gitconfig"
    global_config.write_text(
        "[user]\n\temail = test@example.com\n\tname = Test\n[commit]\n\tgpgsign = false\n"
        # Background maintenance could still write to a repository while its folder is being removed.
        "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n",
        encoding="utf-8",
    )
    environment = {
        "PATH": f"{gh.parent}{os.pathsep}{os.environ.get('PATH', '')}",
        "GIT_CONFIG_GLOBAL": str(global_config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "CONDUCTOR_DEFAULT_BRANCH": "",
    }
    patcher = mock.patch.dict(os.environ, environment)
    patcher.start()
    case.addCleanup(patcher.stop)
    case.addCleanup(os.chdir, os.getcwd())
    return tmp


def make_repository(parent: Path, branch: str = "main", object_format: str = "sha1") -> Path:
    """Create `parent/work` with no commits. Its identity comes from the configuration that `isolate` sets up."""
    git(parent, "init", "-q", f"--object-format={object_format}", "-b", branch, "work")
    return parent / "work"


def make_origin(parent: Path, branch: str = "main", object_format: str = "sha1") -> Path:
    """Create the bare repository `parent/origin.git`."""
    git(parent, "init", "-q", "--bare", f"--object-format={object_format}", "-b", branch, "origin.git")
    return parent / "origin.git"


@cache
def published_repository(branch: str = "main", object_format: str = "sha1") -> Path:
    """The folder of a `work` repository with one commit pushed to the `origin.git` beside it.

    Every caller gets the same folder, because creating it dominates the runtime of the suites that use it. Copy it
    before changing anything; the relative remote URL keeps a copy pointing at its own origin.
    """
    holder = tempfile.TemporaryDirectory(dir=SYSTEM_TMP)
    atexit.register(holder.cleanup)
    root = Path(holder.name).resolve()
    make_origin(root, branch, object_format)
    work = make_repository(root, branch, object_format)
    (work / "tracked.txt").write_text("base\n", encoding="utf-8")
    git(work, "add", "tracked.txt")
    git(work, "commit", "-q", "-m", "initial")
    git(work, "remote", "add", "origin", "../origin.git")
    git(work, "push", "-q", "-u", "origin", branch)
    git(work, "remote", "set-head", "origin", branch)
    return root
