"""Inspect the files selected by a modeled commit without modifying its repo."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryFile
from typing import TYPE_CHECKING

from command_safety.commit import COMMIT_REPLAY_ENV_VARS

from .safety import BlockCommand, launcher_bash

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import BinaryIO

    from command_safety.commit import CommitContext

CONTENT_SELECTION_REASON = (
    "Unable to safely inspect git commit content selection. Refusing possible commit of a review artifact."
)
FILTER_SELECTION_REASON = (
    "Unable to safely inspect git commit content selection because configured clean filters could execute "
    "repository-defined commands."
)
REPO_OPTIONS = {"-C", "--git-dir", "--work-tree", "--namespace"}
REPO_OPTION_PREFIXES = ("--git-dir=", "--work-tree=", "--namespace=")
REPLAY_FLAGS = {
    "--literal-pathspecs",
    "--no-literal-pathspecs",
    "--glob-pathspecs",
    "--noglob-pathspecs",
    "--icase-pathspecs",
    "--no-replace-objects",
}
OMIT_EXTERNAL_COMMANDS = ("--no-ext-diff", "--no-textconv", "--no-renames")


class UninspectableCommit(BlockCommand):
    """The hook cannot tell what the commit selects, so it has not established whether a report is included."""


def selection_error(detail: str) -> BlockCommand:
    return UninspectableCommit(f"{CONTENT_SELECTION_REASON} {detail}")


def safe_git_prefix(args: list[str]) -> list[str]:
    prefix: list[str] = []
    tokens = iter(args)
    for arg in tokens:
        if arg in REPO_OPTIONS:
            value = next(tokens, None)
            if value is None:
                raise selection_error("Repository selection is missing an option value.")
            prefix.extend((arg, value))
        elif arg in REPLAY_FLAGS or arg.startswith(REPO_OPTION_PREFIXES):
            prefix.append(arg)
        elif arg.startswith("-C"):
            prefix.extend(("-C", arg[2:]))
    return prefix


def nul_fields(stream: BinaryIO, error: str) -> Iterator[bytes]:
    pending = b""
    for chunk in iter(lambda: stream.read(64 * 1024), b""):
        fields = (pending + chunk).split(b"\0")
        pending = fields.pop()
        yield from fields
    if pending:
        raise selection_error(error)


class CommitInspection:
    """Replay one validated context using a private command environment."""

    def __init__(self, context: CommitContext) -> None:
        for reason in (context.get("parse_error"), context.get("selection_error")):
            if reason:
                raise UninspectableCommit(reason)
        self.git_args = context.get("git_args", [])
        self.command = [
            "git",
            "--no-pager",
            *safe_git_prefix(self.git_args),
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
        ]
        self.env = os.environ.copy()
        if os.name == "nt":
            # Git Bash converts POSIX repository paths when launching native Git.
            self.command = [launcher_bash(), "-c", 'exec git "$@"', "git", *self.command[1:]]
            self.env.pop("BASH_ENV", None)
        for name in COMMIT_REPLAY_ENV_VARS | {"GIT_EXTERNAL_DIFF", "GIT_PAGER", "PAGER"}:
            self.env.pop(name, None)
        for assignment in context.get("git_env", []):
            name, separator, value = assignment.partition("=")
            if separator and name in COMMIT_REPLAY_ENV_VARS:
                self.env[name] = value
        self.env["GIT_OPTIONAL_LOCKS"] = "0"

        self.mode = context.get("selection_mode", "index")
        self.steps = context.get("staging_steps", [])
        self.pathspecs = context.get("pathspecs", [])
        pathspec_from_file = context.get("pathspec_from_file")
        self.pathspec_file_options: list[str] = []
        if pathspec_from_file is not None:
            self.pathspec_file_options.append(f"--pathspec-from-file={pathspec_from_file}")
            if context.get("pathspec_file_nul"):
                self.pathspec_file_options.append("--pathspec-file-nul")

    def git(
        self,
        *args: str,
        stdin: BinaryIO | int = subprocess.DEVNULL,
        stdout: BinaryIO | int = subprocess.PIPE,
    ) -> subprocess.CompletedProcess[bytes]:
        # Git's messages belong in a refusal. An allowed command must stay silent.
        return subprocess.run(
            [*self.command, *args], env=self.env, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, check=False
        )

    def read_git(
        self,
        detail: str,
        *args: str,
        stdin: BinaryIO | int = subprocess.DEVNULL,
        stdout: BinaryIO | int = subprocess.PIPE,
    ) -> bytes:
        try:
            result = self.git(*args, stdin=stdin, stdout=stdout)
        except (OSError, ValueError) as error:
            raise selection_error(detail) from error
        if result.returncode:
            # Git can print advice after the error and unrelated warnings before it.
            lines = os.fsdecode(result.stderr or b"").splitlines()
            message = " ".join(line.strip() for line in lines if not line.startswith(("hint:", "warning:"))).strip()
            raise selection_error(f"{detail} Git reported: {message[:200]}" if message else detail)
        return result.stdout or b""

    def git_path(self, name: str, detail: str) -> str:
        return os.fsdecode(
            self.read_git(detail, "rev-parse", "--path-format=absolute", "--git-path", name).rstrip(b"\n")
        )

    def override_content_filters(self, error: str) -> set[bytes]:
        """Keep every later Git call of this inspection from running a configured filter. Return the filter names."""
        config = self.git("config", "-z", "--name-only", "--get-regexp", r"^filter\..*\.(clean|process)$")
        if config.returncode == 1:
            return set()
        if config.returncode:
            raise selection_error(error)
        drivers = {
            key[len(b"filter.") :].rsplit(b".", 1)[0]
            for key in config.stdout.split(b"\0")
            if key.startswith(b"filter.") and key.rsplit(b".", 1)[1] in (b"clean", b"process")
        } - {b""}
        for driver in sorted(drivers):
            name = os.fsdecode(driver)
            self.command.extend(("-c", f"filter.{name}.process=", "-c", f"filter.{name}.clean=/bin/cat"))
        return drivers

    def guard_content_filters(self, workspace: Path) -> None:
        """Block when a selected path uses a clean or process filter: Git would run it as a repository-defined command.

        Also overrides the configured filters for every later Git call of this inspection.
        """
        error = "Unable to inspect the content filters configured for the selected paths."
        # Even if the worktree changes after the attribute check, Git must
        # never run the configured filter commands during inspection.
        drivers = self.override_content_filters(error)
        if not drivers:
            return

        if self.steps:
            args = ["--cached", "--others"]
            if not any(token in ("-f", "--force") for step in self.steps for token in step):
                args.append("--exclude-standard")
        elif self.mode == "all" or self.pathspec_file_options:
            args = ["--cached", "--deduplicate"]
        elif self.pathspecs:
            args = ["--cached", "--deduplicate", "--", *self.pathspecs]
        else:
            return
        with TemporaryFile(dir=workspace) as candidates, TemporaryFile(dir=workspace) as attributes:
            self.read_git(error, "ls-files", "-z", *args, stdout=candidates)
            if not candidates.tell():
                return
            candidates.seek(0)
            self.read_git(error, "check-attr", "-z", "--stdin", "filter", stdin=candidates, stdout=attributes)
            if not attributes.tell():
                raise selection_error(error)
            attributes.seek(0)
            fields = nul_fields(attributes, error)
            for _path in fields:
                attribute = next(fields, None)
                value = next(fields, None)
                if attribute != b"filter" or value is None:
                    raise selection_error(error)
                if value in drivers:
                    raise UninspectableCommit(FILTER_SELECTION_REASON)

    def write_effective_paths(self, workspace: Path, output: BinaryIO) -> None:
        """Write the NUL-delimited paths this commit would change to `output`, leaving the repository unchanged.

        Index commits are read with a cached diff. Other selections are staged again in `workspace`, with a copied
        index and a private object store. Raises BlockCommand when a step fails or when a Git prefix alters config or
        attributes, because the paths would then be unknown.
        """
        if self.mode == "index" and not self.steps:
            self.read_git(
                "Unable to read the already staged commit content.",
                "diff",
                "--cached",
                "--name-only",
                "-z",
                *OMIT_EXTERNAL_COMMANDS,
                stdout=output,
            )
            return
        if any(
            arg in ("-c", "--config-env", "--attr-source") or arg.startswith(("--config-env=", "--attr-source="))
            for arg in self.git_args
        ):
            raise selection_error(
                "Git prefixes that alter config or attributes are unsupported for worktree selection."
            )

        original_index = Path(self.git_path("index", "Unable to locate the repository index."))
        work_index = workspace / "work.index"
        if original_index.is_file():
            try:
                shutil.copyfile(original_index, work_index)
            except OSError as error:
                raise selection_error("Unable to copy the repository index for inspection.") from error
        elif original_index.exists():
            raise selection_error("Repository index is not a regular file.")
        self.env["GIT_INDEX_FILE"] = str(work_index)
        self.guard_content_filters(workspace)

        original_objects = self.git_path("objects", "Unable to locate the repository object store.")
        objects = workspace / "objects"
        try:
            objects.mkdir()
        except OSError as error:
            raise selection_error("Unable to create a private object store for inspection.") from error
        alternates = self.env.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")
        self.env["GIT_OBJECT_DIRECTORY"] = str(objects)
        self.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = (
            original_objects + os.pathsep + alternates if alternates else original_objects
        )

        head = self.git("rev-parse", "--verify", "--quiet", "HEAD^{tree}")
        base = (
            head.stdout
            if head.returncode == 0
            else self.read_git("Unable to build an empty base tree for comparison.", "mktree")
        )
        base_tree = os.fsdecode(base.rstrip(b"\n"))
        for step in self.steps:
            self.read_git("Unable to replay preceding git add for inspection.", "add", *step)
        if self.mode == "all":
            self.read_git("Unable to stage tracked worktree changes for inspection.", "add", "-u")
        elif self.mode in ("include", "only"):
            args = self.pathspec_file_options or (["--", *self.pathspecs] if self.pathspecs else [])
            if args:
                self.read_git("Unable to stage the selected pathspecs for inspection.", "add", "-u", *args)
        final_tree = self.write_tree()
        if self.mode == "only":
            final_tree = self.only_tree(workspace, base_tree, final_tree)
        self.read_git(
            "Unable to compare the selected commit content with the base tree.",
            "diff-tree",
            "--no-commit-id",
            "--name-only",
            *OMIT_EXTERNAL_COMMANDS,
            "-r",
            "-z",
            base_tree,
            final_tree,
            stdout=output,
        )

    def write_tree(self) -> str:
        return os.fsdecode(self.read_git("Unable to record the selected commit content.", "write-tree").rstrip(b"\n"))

    def only_tree(self, workspace: Path, base_tree: str, selected_tree: str) -> str:
        self.env["GIT_INDEX_FILE"] = str(workspace / "final.index")
        self.read_git("Unable to rebuild the base tree for the selected commit content.", "read-tree", base_tree)
        args: list[str] = []
        if self.pathspec_file_options:
            args = [*self.pathspec_file_options, selected_tree]
        elif self.pathspecs:
            args = [selected_tree, "--", *self.pathspecs]
        if args:
            self.read_git(
                "Unable to restrict the commit content to the selected pathspecs.", "reset", "-q", "--no-refresh", *args
            )
        return self.write_tree()
