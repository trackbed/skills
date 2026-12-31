"""Gates for skill helpers that report one JSON document.

A refused gate, a failed command, or an invalid invocation raises `Stop`. The helper's `main` catches it and
prints its fields, so every outcome is one JSON line with a documented exit code. A command that fails or cannot
run always stops the helper: a Git or GitHub CLI error is never evidence of absence.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from json_values import JsonObject
from review_process import noninteractive_environment, run_bounded

GATE_EXIT_CODES = {"ok": 0, "blocked": 1, "error": 2}
LOCAL_TIMEOUT = 60


class Stop(Exception):
    """Ends the run with a status other than `ok`; `reason` is the stable code that callers match on."""

    def __init__(self, reason: str, message: str, details: JsonObject | None = None, status: str = "blocked") -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.details = details or {}
        self.status = status


def usage_error(reason: str, message: str) -> Stop:
    """The `error` stop for a helper that was called incorrectly, as opposed to a gate that refused."""
    return Stop(reason, message, status="error")


class JsonArgumentParser(argparse.ArgumentParser):
    """Raises a `usage` error instead of printing usage to stderr and exiting."""

    def error(self, message: str) -> NoReturn:
        raise usage_error("usage", message)


def decode(data: bytes, reason: str = "git_failed") -> str:
    """Decode command output strictly, so a path that is not UTF-8 stops the helper instead of being altered."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Stop(reason, "Command output is not valid UTF-8.") from error


def stderr_tail(result: subprocess.CompletedProcess[bytes]) -> str:
    return result.stderr.decode("utf-8", errors="replace").strip()[-600:]


@dataclass(frozen=True)
class GatedCommands:
    """Runs commands without prompts or input, and raises `Stop` with the caller's `reason` when one fails.

    `report_argv` decides whether a stop may show the whole argument list. When it is false, a stop names only
    the first three words of the command, and a timeout gets its own message because the exception's text quotes
    every argument.
    """

    report_argv: bool

    def run(
        self, argv: Sequence[str], root: Path | None, reason: str, timeout: int = LOCAL_TIMEOUT
    ) -> subprocess.CompletedProcess[bytes]:
        """Stop when the command cannot run or times out; the caller checks the exit status."""
        env = noninteractive_environment(root)
        name = f"`{' '.join(argv[:3])}`"
        try:
            return run_bounded(list(argv), cwd=root, env=env, input=b"", timeout=timeout)
        except (OSError, subprocess.SubprocessError) as error:
            if self.report_argv:
                raise Stop(reason, f"{name} could not run: {error}", {"command": list(argv)}) from error
            if isinstance(error, subprocess.TimeoutExpired):
                raise Stop(reason, f"{name} timed out after {timeout}s.") from error
            raise Stop(reason, f"{name} could not run: {error}") from error

    def failure(
        self, reason: str, argv: Sequence[str], result: subprocess.CompletedProcess[bytes], message: str = ""
    ) -> Stop:
        """The stop for a command that ran and exited with an unexpected status."""
        summary = message or f"`{' '.join(argv[:3])}` failed with exit {result.returncode}."
        details: JsonObject = {"exit_code": result.returncode, "stderr": stderr_tail(result)}
        if self.report_argv:
            details["command"] = list(argv)
        return Stop(reason, summary, details)

    def git(
        self,
        root: Path | None,
        *args: str,
        reason: str = "git_failed",
        ok: tuple[int, ...] = (0,),
        timeout: int = LOCAL_TIMEOUT,
    ) -> subprocess.CompletedProcess[bytes]:
        """Stop unless Git exits with a status in `ok`."""
        argv = ["git", *args]
        result = self.run(argv, root, reason, timeout)
        if result.returncode not in ok:
            raise self.failure(reason, argv, result)
        return result


def emit(status: str, fields: JsonObject, exit_codes: Mapping[str, int] = GATE_EXIT_CODES) -> int:
    """Print the document as one JSON line with sorted keys and return the status's exit code.

    `reason` is null unless `fields` gives one.
    """
    sys.stdout.write(json.dumps({"reason": None, **fields, "status": status}, sort_keys=True) + "\n")
    return exit_codes[status]
