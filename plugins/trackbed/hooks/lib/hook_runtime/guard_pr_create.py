"""Block a direct Pull Request creation while a ship run waits for `trackbed:pr:create`.

`scripts/pr-publish-guard.py begin` marks the worktree before a `--ship`
contract hands publication to `trackbed:pr:create`. While that marker names
the current branch, a command that creates a Pull Request runs only when
`trackbed:pr:create` already recorded a description receipt for the current
`HEAD` in the same run. Without a marker, on another branch, or once the
marker expires, every command passes.

Detection reads the command text and is deliberately broad: inside a ship run
a false match only asks for the receipt that the real publication path holds.
Keep the file names and fields in step with `scripts/pr-publish-guard.py`.
"""

from __future__ import annotations

import os

from .core import plugin_root
from .safety import BlockCommand

GUARD_FILE = "trackbed/pr-publish-guard.json"
RECEIPT_FILE = "trackbed/pr-description-receipt.json"
MAX_AGE_SECONDS = 24 * 60 * 60

_GH = r"(?<![\w./-])(?:[\w./-]*/)?gh"
CREATE_PATTERNS = (
    # `gh pr create` and its `new` alias, allowing global options before `pr`.
    _GH + r"\b[^\n;&|]*?\bpr\s+(?:create|new)\b",
    # REST creation: a write to the repository's pulls collection, never a sub-resource.
    _GH
    + r"\s+api\b(?=[^\n;&|]*?\brepos/[^/\s'\"]+/[^/\s'\"]+/pulls(?:[\s'\"?]|$))"
    + r"(?=[^\n;&|]*?\s(?:-[XfF]|--(?:method|field|raw-field|input)\b))",
    # GraphQL creation.
    r"\bcreatePullRequest\b",
    # A GraphQL request read from a file or stdin cannot be inspected, so treat it as creation.
    _GH + r"\s+api\b(?=[^\n;&|]*?\bgraphql\b)(?=[^\n;&|]*?(?:\s--input\b|=@))",
)
# `pr:create`'s read-only capability probe, only as a whole command.
HELP_PROBE = r"\s*(?:env[ \t]+)?(?:\w+=[\w./:-]*[ \t]+)*" + _GH + r"[ \t]+pr[ \t]+(?:create|new)[ \t]+(?:--help|-h)\s*"


def mask_quoted_separators(command: str) -> str:
    """Blank `;`, `&`, `|`, and newlines that are quoted or escaped, keeping offsets.

    A separator inside a quoted title or body does not end the shell command, so it
    must not end the pattern's search either.
    """
    masked = []
    quote = ""
    escaped = False
    for char in command:
        if escaped:
            escaped = False
            if char in ";&|\n":
                char = " "
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = ""
            elif char in ";&|\n":
                char = " "
        elif char in "'\"":
            quote = char
        masked.append(char)
    return "".join(masked)


def creation_start(command: str) -> int | None:
    """Return the offset of the first Pull Request creation in `command`, or None."""
    # This hook sees every shell command, so skip the regex import for most of them.
    if "gh" not in command and "createPullRequest" not in command:
        return None
    import re

    masked = mask_quoted_separators(command)
    starts = [match.start() for pattern in CREATE_PATTERNS if (match := re.search(pattern, masked))]
    return min(starts, default=None)


def command_directory(command: str, cwd: str, end: int | None = None) -> str:
    """Apply each literal `cd` or `pushd` that runs before offset `end` in `command`."""
    import re
    import shlex

    path_word = r"""(?:"(?:\\[^\n]|[^"\\\n])*"|'[^'\n]*'|\\[^\n]|[^\s;&|()"'\\])+"""
    change = re.compile(rf"(?:^|[\n;&|(])[ \t]*(?:cd|pushd)[ \t]+(?:--[ \t]+)?({path_word})[ \t]*(?=[\n;&|)])")
    prefix = command[:end]
    directory = cwd
    # Match on the masked text so a quoted `; cd x` is not a directory change.
    for match in change.finditer(mask_quoted_separators(prefix)):
        try:
            words = shlex.split(prefix[match.start(1) : match.end(1)])
        except ValueError:
            continue
        if len(words) != 1:
            continue
        candidate = os.path.join(directory, os.path.expanduser(words[0]))
        # A target the hook cannot resolve, such as `cd "$WORKTREE"`, keeps the last known directory.
        if os.path.isdir(candidate):
            directory = os.path.normpath(candidate)
    return directory


def git_state(cwd: str) -> tuple[str, str, str] | None:
    """Return the worktree's git directory, `HEAD` commit, and branch, or None."""
    import subprocess

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--absolute-git-dir", "HEAD", "--symbolic-full-name", "HEAD"],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = result.stdout.decode("utf-8", "replace").splitlines()
    if len(lines) != 3 or not lines[2].startswith("refs/heads/"):
        return None
    return lines[0], lines[1], lines[2][len("refs/heads/") :]


def read_record(path: str) -> dict[str, object] | None:
    """Return a JSON object from `path`, None when absent, or block when unreadable."""
    if not os.path.lexists(path):
        return None
    import json

    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError, RecursionError) as error:
        raise BlockCommand(f"Unable to read {path} ({type(error).__name__}).") from error
    if not isinstance(record, dict):
        raise BlockCommand(f"Unable to read {path}: expected a JSON object.")
    return record


def check(command: str, parse_reason: str, cwd: str = "") -> None:  # noqa: ARG001 - shared handler signature
    """Raise BlockCommand for a Pull Request creation that the active ship run holds no matching receipt for."""
    command = command.replace("\\\n", "")
    start = creation_start(command)
    if start is None:
        return
    import re

    if re.fullmatch(HELP_PROBE, command):
        return
    state = git_state(command_directory(command, cwd or os.getcwd(), start))
    if state is None:
        return
    git_dir, head, branch = state
    guard_path = os.path.join(git_dir, GUARD_FILE)
    guard = read_record(guard_path)
    if guard is None or guard.get("branch") != branch:
        return
    import time

    started = guard.get("started_at")
    if isinstance(started, (int, float)) and time.time() - started > MAX_AGE_SECONDS:
        return

    receipt = read_record(os.path.join(git_dir, RECEIPT_FILE))
    run_id = guard.get("run_id")
    if (
        receipt is not None
        and isinstance(run_id, str)
        and receipt.get("run_id") == run_id
        and receipt.get("branch") == branch
        and receipt.get("head") == head
    ):
        return

    root = plugin_root()
    raise BlockCommand(
        f"Pull Request creation blocked: a trackbed ship run is publishing branch {branch}, "
        "and trackbed:pr:create has not recorded a description receipt for the current HEAD. "
        "Publish through trackbed:pr:create with --require-generated-description "
        f"--publish-guard-run-id {run_id}, which generates and validates the title and body "
        "and records the receipt before it creates the Pull Request. "
        "If no ship run should be active, end it with "
        f'`python3 "{root}/scripts/pr-publish-guard.py" end --run-id {run_id}`.'
    )
