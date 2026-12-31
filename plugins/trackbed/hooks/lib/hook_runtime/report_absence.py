"""Prove that a commit the parser cannot replay has no protected report to include.

`git add "$F"` hides which files it stages, but not which reports exist. When every
command in the list is known not to bring in files under a name the hook cannot see,
and no repository it can reach holds a new or changed report, the unreadable arguments do not matter.
Anything this module does not recognize keeps the original refusal.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from command_safety.commit import COMMIT_REPLAY_ENV_VARS
from command_safety.lexer import replace_command_substitutions, split_segments, tokenize
from command_safety.syntax import _is_assignment, _redirection_token_count
from command_safety.vocabulary import COMMAND_SUBSTITUTION_PREFIX

from .commit_selection import OMIT_EXTERNAL_COMMANDS, CommitInspection
from .safety import BlockCommand, launcher_bash

# Commands that write only through a shell redirection, which is checked separately.
# Leave out any command with an option that writes a file or runs another command.
READ_ONLY_COMMANDS = {
    ":", "[", "[[", "basename", "cat", "cut", "date", "dirname", "echo", "exit", "false", "grep", "head", "ls",
    "mkdir", "printf", "pwd", "read", "set", "sleep", "tail", "test", "tr", "true", "wc",
}  # fmt: skip
# Git commands that never write a worktree file. `--output` is refused below.
GIT_COMMANDS = {
    "add", "commit", "diff", "log", "ls-files", "merge-base", "push", "rev-list", "rev-parse", "show", "status",
}  # fmt: skip
GIT_FLAGS = {"--no-pager", "-P"}
# Other `git add` options, such as `--chmod`, can stage a change to an unmodified file.
ADD_OPTIONS = {"-A", "--all", "-u", "--update", "-f", "--force", "-Af", "-fA", "-v", "--verbose", "--"}
# These can run a program from the Git configuration while they show a diff.
DIFF_COMMANDS = {"diff", "log", "show"}
DIFF_PROGRAMS = r"^diff\.(external|.*\.(command|textconv))$"
GIT_CONFIG = re.compile(r"(?:user\.(?:name|email)|commit\.gpgsign|core\.quotepath)=", re.IGNORECASE)
LEADING_WORDS = {"(", "{", "!", "if", "elif", "while", "until", "then", "else", "do"}
CLOSING_WORDS = {")", "}", "fi", "done"}
# Changing one of these changes which program, directory, or repository a later word means.
RISKY_VARIABLE = re.compile(r"(?:GIT_(?!AUTHOR_|COMMITTER_)\w*|PATH|CDPATH|HOME|ENV|BASH_ENV|LD_\w*|DYLD_\w*)(?:=|\Z)")
# `git add` stages an ignored file only when forced, or when the command changes what is ignored.
REACHES_IGNORED = re.compile(r"(?<![\w-])-[A-Za-z]*f|--f|ignore|exclude", re.IGNORECASE)
DYNAMIC = re.compile(r"[$`*?\[{~]|" + re.escape(COMMAND_SUBSTITUTION_PREFIX))


class Unproven(Exception):
    """The command does something this proof does not cover."""


class CommandSurvey:
    """Collect every directory and file name the command can reach, or raise Unproven."""

    def __init__(self, command: str, directories: list[str]) -> None:
        self.directories = list(directories)
        self.delimiters: set[str] = set()
        self.may_force_add = REACHES_IGNORED.search(command) is not None
        self.shows_diff = False
        self.names = re.split(r"[\s'\"`;&|<>(){}$=,:\\]+", command)
        self.survey(command)

    def survey(self, command: str) -> None:
        text, substitutions = replace_command_substitutions(command)
        for substitution in substitutions:
            self.survey(substitution)
        for segment, _separator in split_segments(tokenize(text)):
            self.redirections(segment)
            self.segment(segment)

    def redirections(self, tokens: list[str]) -> None:
        """Record redirection targets. Quotes are gone here, so a `>` inside a quoted word counts too."""
        for index, token in enumerate(tokens):
            for part in token.split(">")[1:]:
                target = part.lstrip("|&")
                words = target.split() or tokens[index + 1 : index + 2]
                # An attached target can hold spaces, as in `>"my plan.md"`. Text such as `a -> b` cannot be one.
                attached = target[:1].strip() != ""
                if words and DYNAMIC.search(target if attached else words[0]):
                    raise Unproven
                self.names.extend((*words[:1], target))

    def segment(self, tokens: list[str]) -> None:
        if any(RISKY_VARIABLE.match(token) for token in tokens):
            raise Unproven
        start = 0
        while start < len(tokens) and (tokens[start] in LEADING_WORDS or _is_assignment(tokens[start])):
            start += 1
        end = len(tokens)
        while end > start and tokens[end - 1] == ")":
            end -= 1
        # A function definition or a process substitution.
        if any(token in {"(", ")"} for token in tokens[start:end]):
            raise Unproven
        words = []
        while start < end:
            skipped = _redirection_token_count(tokens, start)
            if not skipped:
                words.append(tokens[start])
            elif tokens[start].startswith("<<"):
                self.delimiters.add("".join(tokens[start : start + skipped]).lstrip("<-"))
            start += skipped or 1
        # The tokenizer drops a heredoc's body but leaves its closing line behind.
        if not words or words[0] == "for" or (len(words) == 1 and words[0] in self.delimiters):
            return
        if words[0] in CLOSING_WORDS:
            if len(words) > 1:
                raise Unproven
        elif words[0] == "cd":
            self.enter(words[1:])
        elif words[0] == "git":
            self.git(words[1:])
        elif words[0] not in READ_ONLY_COMMANDS:
            raise Unproven

    def enter(self, arguments: list[str]) -> None:
        """Add the target of `cd` or `git -C`. Earlier directories stay, because the change may not take effect."""
        if len(arguments) != 1 or not arguments[0] or arguments[0].startswith("-") or DYNAMIC.search(arguments[0]):
            raise Unproven
        found: list[str] = []
        for directory in self.directories:
            path = os.path.join(directory, arguments[0])
            # The shell resolves `link/..` by name, and Git resolves it on disk.
            found.extend(candidate for candidate in (path, os.path.normpath(path)) if os.path.isdir(candidate))
        if not found:
            raise Unproven
        self.directories = list(dict.fromkeys(self.directories + found))

    def git(self, arguments: list[str]) -> None:
        index = 0
        while index < len(arguments) and arguments[index].startswith("-"):
            option = arguments[index]
            value = arguments[index + 1 : index + 2]
            if option == "-C":
                self.enter(value)
                index += 2
            elif option == "-c" and value and GIT_CONFIG.match(value[0]):
                index += 2
            elif option in GIT_FLAGS:
                index += 1
            else:
                raise Unproven
        if index >= len(arguments) or arguments[index] not in GIT_COMMANDS:
            raise Unproven
        subcommand, options = arguments[index], arguments[index + 1 :]
        if any(option.startswith("--ou") for option in options):
            raise Unproven
        self.shows_diff = self.shows_diff or subcommand in DIFF_COMMANDS
        if subcommand == "add":
            if "--" in options:
                options = options[: options.index("--")]
            if any(option.startswith("-") and option not in ADD_OPTIONS for option in options):
                raise Unproven
            # Without a `--` before it, an expansion can turn out to be `-f`.
            if any("$" in option or COMMAND_SUBSTITUTION_PREFIX in option for option in options):
                self.may_force_add = True


def load_pathspecs(root: str, list_path: str) -> list[str]:
    """Return Git pathspecs that match at least every path the protected patterns match."""
    script = (
        'source "$1" && load_review_artifact_patterns "$2" fallback all REVIEW_OVERVIEW.md && '
        "printf '%s\\0' \"${REVIEW_ARTIFACT_PATTERNS[@]}\""
    )
    env = os.environ.copy()
    env.pop("BASH_ENV", None)
    result = subprocess.run(
        [launcher_bash(), "-c", script, "review-artifacts", root + "/scripts/lib/review-artifacts.sh", list_path],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        env=env,
        check=True,
    )
    patterns = [os.fsdecode(pattern) for pattern in result.stdout.split(b"\0") if pattern]
    if not patterns:
        raise Unproven
    return [f":(top){prefix}{pattern}" for pattern in patterns for prefix in ("", "*/")]


def inside_checkout(directory: str) -> bool:
    """Tell a plain directory, where no commit can run, from a repository that Git may fail to read."""
    path = os.path.realpath(directory)
    while not os.path.lexists(os.path.join(path, ".git")):
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent
    return True


def worktree_roots(directories: list[str]) -> list[str]:
    roots = []
    for directory in directories:
        if inside_checkout(directory):
            inspection = CommitInspection({"git_args": ["-C", directory]})
            root = inspection.read_git("Unable to locate the worktree.", "rev-parse", "--show-toplevel")
            roots.append(os.fsdecode(root.rstrip(b"\n")))
    if not roots:
        raise Unproven
    return list(dict.fromkeys(roots))


def refuse_configured_programs(inspection: CommitInspection, shows_diff: bool) -> None:
    """Raise when the command would run a program from the Git configuration, which could create a report."""
    with TemporaryDirectory(prefix="confirm-review-responses.") as workspace:
        inspection.guard_content_filters(Path(workspace))
    # `git config` exits 1 when no setting matches.
    if shows_diff and inspection.git("config", "--name-only", "--get-regexp", DIFF_PROGRAMS).returncode != 1:
        raise Unproven


def candidate_paths(command: str, cwd: str, plugin: str, list_path: str) -> bytes | None:
    """Return the NUL-delimited paths the command could commit or names, or None when that is unknown.

    The caller may allow the command only when none of them matches a protected pattern.
    """
    if any(name in os.environ for name in COMMIT_REPLAY_ENV_VARS | {"GIT_EXTERNAL_DIFF"}):
        return None
    detail = "Unable to list the repository's files."
    try:
        survey = CommandSurvey(command, list(dict.fromkeys(path for path in (os.getcwd(), cwd) if path)))
        untracked = ["--others"] if survey.may_force_add else ["--others", "--exclude-standard"]
        pathspecs = load_pathspecs(plugin, list_path)
        found = b"".join(os.fsencode(name) + b"\0" for name in dict.fromkeys(survey.names) if name)
        for root in worktree_roots(survey.directories):
            inspection = CommitInspection(
                {"git_args": ["-C", root], "staging_steps": [["-f" if survey.may_force_add else "-A"]]}
            )
            refuse_configured_programs(inspection, survey.shows_diff)
            for listing in (
                # An unchanged tracked report cannot enter the commit.
                ["diff-files", "--name-only", "-z"],
                ["ls-files", "-z", *untracked],
                ["diff", "--cached", "--name-only", "-z", *OMIT_EXTERNAL_COMMANDS],
            ):
                found += inspection.read_git(detail, *listing, "--", *pathspecs)
    except (BlockCommand, Unproven, OSError, RecursionError, ValueError, subprocess.SubprocessError):
        return None
    return found
