"""Bounded, noninteractive review subprocess helpers; callers supply deadlines and the error git and gh_json raise."""

from __future__ import annotations

import json
import os
import re
import shlex
import signal
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from types import FrameType
from typing import Literal, overload

# The variables that decide which Git runs and which configuration files it reads.
GIT_CONFIG_VARIABLES = ("PATH", "HOME", "XDG_CONFIG_HOME")


@lru_cache(maxsize=64)
def _read_ssh_command(directory: str, git_variables: tuple[tuple[str, str], ...]) -> str:
    """Read core.sshCommand; `git_variables` only tells apart environments that can read a different value."""
    result = subprocess.run(
        ["git", "config", "--get", "core.sshCommand"],
        cwd=directory,
        env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def configured_ssh_command(cwd: str | os.PathLike[str] | None = None) -> str:
    """The repository's core.sshCommand, or an empty string when it is unset or unreadable.

    Every bounded command needs it, so it is read once per directory and Git environment. A failed read is retried.
    """
    variables = tuple(
        sorted(item for item in os.environ.items() if item[0].startswith("GIT_") or item[0] in GIT_CONFIG_VARIABLES)
    )
    try:
        return _read_ssh_command(os.path.abspath(cwd or "."), variables)
    except (OSError, subprocess.SubprocessError):
        return ""


def noninteractive_environment(
    cwd: str | os.PathLike[str] | None = None, *, preserve_ssh_command: bool = False
) -> dict[str, str]:
    """Suppress prompts and optionally let Git resolve SSH for each repository."""
    env = dict(
        os.environ,
        GH_PROMPT_DISABLED="1",
        GIT_TERMINAL_PROMPT="0",
        GCM_INTERACTIVE="Never",
        GIT_OPTIONAL_LOCKS="0",
    )
    if preserve_ssh_command:
        # run_bounded detaches the terminal. Also disable GUI prompts from Git and OpenSSH.
        return dict(env, GIT_ASKPASS="", SSH_ASKPASS="", SSH_ASKPASS_REQUIRE="never")

    # Git chooses GIT_SSH_COMMAND, core.sshCommand, GIT_SSH, then ssh, in that order.
    ssh = os.environ.get("GIT_SSH_COMMAND") or configured_ssh_command(cwd)
    if not ssh:
        ssh = shlex.quote(os.environ.get("GIT_SSH") or "ssh")
    return dict(env, GIT_SSH_COMMAND=f"{ssh} -oBatchMode=yes")


@overload
def run_bounded(
    argv: Sequence[str],
    *,
    timeout: float,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    input: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]: ...


@overload
def run_bounded(
    argv: Sequence[str],
    *,
    timeout: float,
    text: Literal[True],
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    input: str | None = None,
) -> subprocess.CompletedProcess[str]: ...


def run_bounded(
    argv: Sequence[str],
    *,
    timeout: float,
    text: bool = False,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    input: str | bytes | None = None,
) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
    """Capture output, preserving native launch/timeout exceptions and cleaning descendants.

    Input defaults to EOF. Without `env`, the command gets `noninteractive_environment(cwd)`.
    On the main thread, HUP/TERM clean the process group before the prior signal
    disposition runs; KeyboardInterrupt and other exceptions also clean the group.
    """
    proc = subprocess.Popen(
        list(argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        text=text,
        cwd=cwd,
        env=noninteractive_environment(cwd) if env is None else env,
    )
    previous: dict[int, Callable[[int, FrameType | None], object] | int | None] = {}

    def cleanup() -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()

    def interrupted(signum: int, frame: FrameType | None) -> None:
        cleanup()
        handler = previous[signum]
        signal.signal(signum, handler)
        if callable(handler):
            handler(signum, frame)
        else:
            os.kill(os.getpid(), signum)

    try:
        if threading.current_thread() is threading.main_thread():
            for signum in (signal.SIGHUP, signal.SIGTERM):
                handler = signal.getsignal(signum)
                if handler != signal.SIG_IGN:
                    previous[signum] = handler
                    signal.signal(signum, interrupted)
        stdout, stderr = proc.communicate(input, timeout=timeout)
        return subprocess.CompletedProcess(list(argv), proc.returncode, stdout, stderr)
    except BaseException:
        cleanup()
        raise
    finally:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
        for previous_signum, handler in previous.items():
            signal.signal(previous_signum, handler)


def run(
    argv: Sequence[str], timeout: float, input: bytes | None = None, cwd: str | os.PathLike[str] | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run without a shell, prompts, or color; a timeout or launch failure becomes exit 124 or 127.

    The failure reason goes to stderr, so callers handle every outcome through the exit status.
    """
    try:
        return run_bounded(
            list(argv), cwd=cwd, env=dict(noninteractive_environment(cwd), NO_COLOR="1"), input=input, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(argv), 124, b"", f"timed out after {timeout}s".encode())
    except OSError as error:
        return subprocess.CompletedProcess(list(argv), 127, b"", str(error).encode())


def tail(data: bytes) -> str:
    """The last 300 characters of command output, on one line."""
    return " ".join(data.decode("utf-8", "replace").split())[-300:]


def git(*args: str, error: type[Exception], timeout: float, input: bytes | None = None) -> str:
    """The command's standard output; a failure raises `error` naming the git subcommand."""
    result = run(["git", *args], timeout, input)
    if result.returncode != 0:
        command = next((arg for arg in args if not arg.startswith("-") and "=" not in arg), "command")
        raise error(f"`git {command}` failed: {tail(result.stderr) or f'exit {result.returncode}'}")
    return result.stdout.decode("utf-8", "replace")


def gh_json(*args: str, what: str, error: type[Exception], timeout: float, verb: str = "read") -> object:
    """The parsed JSON output, or None for empty output; a failed or unparsable read raises `error` naming `what`."""
    result = run(["gh", *args], timeout)
    if result.returncode != 0:
        raise error(f"could not {verb} {what}: {tail(result.stderr) or f'gh exited {result.returncode}'}")
    try:
        value: object = json.loads(result.stdout or b"null")
    except ValueError as problem:
        raise error(f"could not parse {what}: {problem}") from problem
    return value


def is_ancestor(ancestor: str, descendant: str, *, timeout: float) -> bool:
    return run(["git", "merge-base", "--is-ancestor", ancestor, descendant], timeout).returncode == 0


def object_id_pattern(object_format: str | None = None) -> re.Pattern[str]:
    """Use with fullmatch() for lowercase Git IDs in the given format or either supported format."""
    patterns = {name: f"[0-9a-f]{{{length}}}" for name, length in (("sha1", 40), ("sha256", 64))}
    if object_format is None:
        return re.compile("|".join(patterns.values()))
    try:
        return re.compile(patterns[object_format])
    except KeyError as error:
        raise ValueError(f"Unsupported Git object format {object_format!r}.") from error


def parse_ls_remote_ref(output: bytes, ref: str, object_id: re.Pattern[str]) -> str | None:
    """Parse stdout from a successful ls-remote call.

    Return None for empty stdout or the object ID from one exact ref line.
    Raise ValueError for malformed or ambiguous output.
    """
    if not output:
        return None
    if output.endswith(b"\n") and output.count(b"\n") == 1:
        fields = output[:-1].split(b"\t")
        if len(fields) == 2 and fields[1] == ref.encode("utf-8"):
            oid = fields[0].decode("ascii", errors="replace")
            if object_id.fullmatch(oid):
                return oid
    raise ValueError("git ls-remote returned malformed or ambiguous output.")


def valid_branch(name: object, *, timeout: float) -> bool:
    if not isinstance(name, str) or not name:
        return False
    # `check-ref-format --branch` expands `@{-N}`, so require it to echo the name unchanged.
    checked = run(["git", "check-ref-format", "--branch", name], timeout)
    return checked.returncode == 0 and checked.stdout.decode("utf-8", "replace").strip() == name
