"""Block commits whose effective content includes protected review reports."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, cast

from command_safety.commit import CommitContext, commit_contexts

from .core import plugin_root
from .safety import BlockCommand, launcher_bash

if TYPE_CHECKING:
    from typing import BinaryIO

    from .commit_selection import UninspectableCommit

DECODE_REASON = "Unable to safely decode git commit context. Refusing possible commit of a review artifact."
SCHEMA_REASON = f"{DECODE_REASON} Parser output does not match the commit-context field contract."
NUL_REASON = f"{DECODE_REASON} A commit-context value carries a NUL byte, which no git argument can hold."
PATTERN_REASON = "Unable to inspect protected review artifact patterns. Refusing possible commit of a review artifact."
WORKSPACE_REASON = f"{DECODE_REASON} Unable to create a private workspace for commit inspection."

RETRY_ADVICE = "Run git add as its own command first, then git commit, so the hook can read the staged files."


def validate_string(value: object) -> None:
    if not isinstance(value, str):
        raise BlockCommand(SCHEMA_REASON)
    if "\0" in value:
        raise BlockCommand(NUL_REASON)


def validate_strings(values: object) -> None:
    if not isinstance(values, list):
        raise BlockCommand(SCHEMA_REASON)
    for value in values:
        validate_string(value)


def validate_contexts(value: object) -> list[CommitContext]:
    """Raise BlockCommand unless every parser field has the type and selection mode the replay expects."""
    if not isinstance(value, list):
        raise BlockCommand(SCHEMA_REASON)
    for context in value:
        if not isinstance(context, dict):
            raise BlockCommand(SCHEMA_REASON)
        for field in ("parse_error", "selection_error", "selection_mode", "pathspec_from_file"):
            if field in context:
                validate_string(context[field])
        for field in ("git_args", "git_env", "pathspecs"):
            validate_strings(context.get(field, []))
        if not isinstance(context.get("pathspec_file_nul", False), bool):
            raise BlockCommand(SCHEMA_REASON)
        steps = context.get("staging_steps", [])
        if not isinstance(steps, list):
            raise BlockCommand(SCHEMA_REASON)
        for step in steps:
            validate_strings(step)
        if context.get("selection_mode", "index") not in ("index", "all", "include", "only"):
            from .commit_selection import selection_error

            raise selection_error("Unsupported commit content selection mode.")
    return cast("list[CommitContext]", value)


def protected_paths(root: str, list_path: str, paths: BinaryIO) -> bytes:
    """Return the NUL-delimited subset of `paths` that matches the protected report patterns."""
    import subprocess

    # Keep shell glob semantics and list loading shared with the review tools.
    # Quoted arguments and NUL-delimited stdin carry data only.
    env = os.environ.copy()
    env.pop("BASH_ENV", None)
    matcher = 'source "$1" && protected_review_artifact_paths "$2"'
    try:
        result = subprocess.run(
            [launcher_bash(), "-c", matcher, "review-artifacts", root + "/scripts/lib/review-artifacts.sh", list_path],
            stdin=paths,
            stdout=subprocess.PIPE,
            env=env,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise BlockCommand(PATTERN_REASON) from error
    return result.stdout


def allow_without_reports(command: str, cwd: str, root: str, list_path: str, refusal: UninspectableCommit) -> None:
    """Raise `refusal` unless no protected report can be part of a commit this command makes."""
    from tempfile import TemporaryFile

    from .report_absence import candidate_paths

    candidates = candidate_paths(command, cwd, root, list_path)
    if candidates is not None:
        with TemporaryFile() as paths:
            paths.write(candidates)
            paths.seek(0)
            if not protected_paths(root, list_path, paths):
                return
    if "git add" in command:
        raise BlockCommand(f"{refusal} {RETRY_ADVICE}") from refusal
    raise refusal


def check(command: str, parse_reason: str, cwd: str = "") -> None:
    """Raise BlockCommand when a commit would include a protected report or cannot be inspected."""
    contexts = validate_contexts(commit_contexts(command, parse_reason))
    if not contexts:
        return

    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .commit_selection import CommitInspection, UninspectableCommit, selection_error

    root = plugin_root()
    list_path = os.environ.get("CONFIRM_REVIEW_ARTIFACT_LIST_FILE") or root + "/hooks/confirm-review-artifacts.txt"
    temp_parent = os.environ.get("TMPDIR") or (None if os.name == "nt" else "/tmp")
    try:
        with TemporaryDirectory(prefix="confirm-review-responses.", dir=temp_parent) as tmp:
            workspace = Path(tmp)
            with (workspace / "effective-paths").open("w+b") as paths:
                for index, context in enumerate(contexts):
                    inspection = CommitInspection(context)
                    context_workspace = workspace / str(index)
                    context_workspace.mkdir()
                    inspection.write_effective_paths(context_workspace, paths)
                    if paths.tell():
                        paths.seek(-1, os.SEEK_END)
                        if paths.read(1) != b"\0":
                            raise selection_error("Git returned an incomplete path list.")
                if not paths.tell():
                    return
                paths.seek(0)
                blocked = protected_paths(root, list_path, paths)
    except UninspectableCommit as refusal:
        allow_without_reports(command, cwd, root, list_path, refusal)
        return
    except OSError as error:
        raise BlockCommand(WORKSPACE_REASON) from error

    if blocked:
        names = ",".join(dict.fromkeys(os.fsdecode(name) for name in blocked[:-1].split(b"\0")))
        location = list_path[len(root) + 1 :] if list_path.startswith(root + "/") else list_path
        raise BlockCommand(
            f"Review artifact file(s) staged for commit: {names}. "
            "Unstage these files or select commit paths that exclude them. "
            f"To intentionally allow them, edit {location} before retrying."
        )
