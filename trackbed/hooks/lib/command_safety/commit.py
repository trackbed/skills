"""`commit-contexts` mode: model what a `git commit` in the command would stage.

See README.md#git-command-parser-mode-contracts in the parent directory for
the return contract and commit-context field schema.
"""

from __future__ import annotations

import os
import re
from typing import Literal, Optional, TypedDict

from .lexer import (
    replace_command_substitutions,
    split_segments,
    tokenize,
)
from .prefix import (
    _extract_shell_inline_command,
    _filter_environment_assignments,
    normalize_command_prefix,
)
from .structs import _StructValue
from .syntax import (
    ENV_PERSISTING_CONTROL_TOKENS,
    SHELL_EXECUTABLES,
    SHELL_KEYWORDS_WITH_SUBSHELL_CLOSE,
    _basename_no_unescape,
    _is_assignment,
    _is_bare_redirection,
    _redirection_token_count,
)
from .vocabulary import (
    COMMAND_SUBSTITUTION_PREFIX,
    GIT_GLOBAL_END_OF_OPTIONS,
    GIT_GLOBAL_OPTION_AMBIGUOUS,
    GIT_GLOBAL_OPTION_FLAG,
    GIT_GLOBAL_OPTION_WITH_VALUE,
    classify_git_global_option,
    extract_placeholder_indexes,
)

CommitSelectionMode = Literal["index", "all", "include", "only", "add"]


class CommitContext(TypedDict, total=False):
    git_args: list[str]
    git_env: list[str]
    staging_steps: list[list[str]]
    selection_mode: CommitSelectionMode
    pathspecs: list[str]
    pathspec_from_file: str
    pathspec_file_nul: bool
    selection_error: str
    parse_error: str


COMMIT_REPLAY_ENV_VARS = {
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_NAMESPACE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
}
COMMIT_SELECTION_LONG_OPTIONS_WITH_VALUE = {
    "--author",
    "--cleanup",
    "--date",
    "--file",
    "--fixup",
    "--message",
    "--reedit-message",
    "--reuse-message",
    "--squash",
    "--template",
    "--trailer",
}
COMMIT_SELECTION_LONG_OPTIONS_WITH_OPTIONAL_VALUE = {
    "--gpg-sign",
    "--untracked-files",
}
COMMIT_SELECTION_LONG_OPTIONS_WITHOUT_VALUE = {
    "--ahead-behind",
    "--allow-empty",
    "--allow-empty-message",
    "--amend",
    "--branch",
    "--dry-run",
    "--edit",
    "--long",
    "--no-ahead-behind",
    "--no-amend",
    "--no-branch",
    "--no-dry-run",
    "--no-edit",
    "--no-gpg-sign",
    "--no-long",
    "--no-null",
    "--no-porcelain",
    "--no-post-rewrite",
    "--no-quiet",
    "--no-short",
    "--no-signoff",
    "--no-status",
    "--no-verbose",
    "--no-verify",
    "--null",
    "--porcelain",
    "--post-rewrite",
    "--quiet",
    "--reset-author",
    "--short",
    "--signoff",
    "--status",
    "--verbose",
    "--verify",
}
COMMIT_SELECTION_SHORT_OPTIONS_WITH_VALUE = {"C", "F", "c", "m", "t"}
COMMIT_SELECTION_SHORT_OPTIONS_WITH_OPTIONAL_VALUE = {"S", "u"}
COMMIT_SELECTION_LONG_MODES: dict[str, CommitSelectionMode] = {
    "--all": "all",
    "--include": "include",
    "--only": "only",
}
COMMIT_SELECTION_ERROR_PREFIX = "Unable to safely inspect git commit content selection:"
UNSAFE_REPO_SELECTION_REASON = (
    "Unable to safely determine the git commit target because repository selection uses command substitution. "
    "Use a literal path or commit from within the target repo."
)


def commit_selection_error(detail: str) -> CommitContext:
    return {"selection_error": f"{COMMIT_SELECTION_ERROR_PREFIX} {detail}"}


def parse_commit_selection(args: list[str]) -> CommitContext:
    scanned = _scan_commit_options(args)
    if isinstance(scanned, str):
        return commit_selection_error(scanned)
    return _validate_commit_selection(scanned)


class _CommitOptions:
    __slots__ = ("explicit_modes", "pathspecs", "pathspec_from_file", "pathspec_file_nul")

    def __init__(self) -> None:
        self.explicit_modes: set[CommitSelectionMode] = set()
        self.pathspecs: list[str] = []
        self.pathspec_from_file: Optional[str] = None
        self.pathspec_file_nul = False


def _scan_commit_options(args: list[str]) -> _CommitOptions | str:
    """Collect what the `git commit` arguments select, or return the reason they cannot be modeled.

    An unknown long option is refused rather than skipped: if it took a value, that value would be misread
    as a pathspec.
    """
    options = _CommitOptions()
    after_separator = False
    idx = 0

    while idx < len(args):
        arg = args[idx]
        # The shell removes redirections before git sees its arguments, even
        # after `--`. Option values never reach this check: their options
        # consume them below.
        redirection_tokens = _redirection_token_count(args, idx)
        if redirection_tokens:
            if redirection_tokens == 1 and _is_bare_redirection(arg):
                return f"redirection {arg} has no target."
            idx += redirection_tokens
            continue

        if after_separator:
            options.pathspecs.append(arg)
            idx += 1
            continue

        if arg == "--":
            after_separator = True
            idx += 1
            continue

        if arg in {"--patch", "--interactive"}:
            return "--patch and --interactive cannot be modeled without running an interactive staging session."

        explicit_mode = COMMIT_SELECTION_LONG_MODES.get(arg)
        if explicit_mode is not None:
            options.explicit_modes.add(explicit_mode)
            idx += 1
            continue

        if arg in {"--no-all", "--no-include", "--no-only", "--no-pathspec-from-file", "--no-pathspec-file-nul"}:
            return f"{arg} content-selection negation is unsupported."

        if arg == "--pathspec-from-file":
            if idx + 1 >= len(args):
                return "--pathspec-from-file is missing its file."
            options.pathspec_from_file = args[idx + 1]
            idx += 2
            continue

        if arg.startswith("--pathspec-from-file="):
            options.pathspec_from_file = arg.split("=", 1)[1]
            idx += 1
            continue

        if arg == "--pathspec-file-nul":
            options.pathspec_file_nul = True
            idx += 1
            continue

        if arg in COMMIT_SELECTION_LONG_OPTIONS_WITH_VALUE:
            if idx + 1 >= len(args):
                return f"{arg} is missing its value."
            idx += 2
            continue

        option_name, separator, _ = arg.partition("=")
        if separator and option_name in COMMIT_SELECTION_LONG_OPTIONS_WITH_VALUE:
            idx += 1
            continue

        if (
            arg in COMMIT_SELECTION_LONG_OPTIONS_WITH_OPTIONAL_VALUE
            or separator
            and option_name in COMMIT_SELECTION_LONG_OPTIONS_WITH_OPTIONAL_VALUE
            or arg in COMMIT_SELECTION_LONG_OPTIONS_WITHOUT_VALUE
        ):
            idx += 1
            continue

        if arg.startswith("--"):
            return f"unrecognized commit option {arg}."

        if arg.startswith("-") and arg != "-":
            cluster = arg[1:]
            consume_next = False
            for position, letter in enumerate(cluster):
                if letter == "a":
                    options.explicit_modes.add("all")
                    continue
                if letter == "i":
                    options.explicit_modes.add("include")
                    continue
                if letter == "o":
                    options.explicit_modes.add("only")
                    continue
                if letter == "p":
                    return "-p cannot be modeled without running an interactive staging session."
                if letter in COMMIT_SELECTION_SHORT_OPTIONS_WITH_VALUE:
                    consume_next = position == len(cluster) - 1
                    break
                if letter in COMMIT_SELECTION_SHORT_OPTIONS_WITH_OPTIONAL_VALUE:
                    break
            if consume_next:
                if idx + 1 >= len(args):
                    return f"-{cluster[-1]} is missing its value."
                idx += 2
            else:
                idx += 1
            continue

        options.pathspecs.append(arg)
        idx += 1
    return options


def _validate_commit_selection(options: _CommitOptions) -> CommitContext:
    pathspecs = options.pathspecs
    pathspec_from_file = options.pathspec_from_file
    if len(options.explicit_modes) > 1:
        return commit_selection_error("conflicting --all, --include, and --only modes are unsupported.")
    if pathspec_from_file is not None and pathspecs:
        return commit_selection_error("--pathspec-from-file cannot be combined with command-line pathspecs.")
    if options.pathspec_file_nul and pathspec_from_file is None:
        return commit_selection_error("--pathspec-file-nul requires --pathspec-from-file.")
    if pathspec_from_file == "":
        return commit_selection_error("--pathspec-from-file is missing its file.")
    if pathspec_from_file == "-":
        return commit_selection_error("--pathspec-from-file=- depends on consumed hook stdin.")
    if (
        any(COMMAND_SUBSTITUTION_PREFIX in pathspec for pathspec in pathspecs)
        or pathspec_from_file is not None
        and COMMAND_SUBSTITUTION_PREFIX in pathspec_from_file
    ):
        return commit_selection_error("command substitution in a pathspec cannot be replayed safely.")

    has_pathspecs = bool(pathspecs) or pathspec_from_file is not None
    default_mode: CommitSelectionMode = "only" if has_pathspecs else "index"
    selection_mode = next(iter(options.explicit_modes), default_mode)
    if selection_mode == "all" and has_pathspecs:
        return commit_selection_error("--all cannot be combined with pathspec selection.")
    if selection_mode == "index":
        return {}

    selection: CommitContext = {
        "selection_mode": selection_mode,
        "pathspecs": pathspecs,
    }
    if pathspec_from_file is not None:
        selection["pathspec_from_file"] = pathspec_from_file
        selection["pathspec_file_nul"] = options.pathspec_file_nul
    return selection


def _unset_replay_env(assignments: list[str], key: str) -> None:
    assignments[:] = [assignment for assignment in assignments if assignment.split("=", 1)[0] != key]


def _set_replay_env(assignments: list[str], key: str, value: str) -> None:
    _unset_replay_env(assignments, key)
    assignments.append(f"{key}={value}")


def _lookup_replay_env(assignments: list[str], key: str) -> Optional[str]:
    for assignment in assignments:
        assignment_key, _, assignment_value = assignment.partition("=")
        if assignment_key == key:
            return assignment_value
    return None


class _ReplayEnvironment:
    """Track the command environment and the shell state that can outlive it."""

    __slots__ = ("command_env", "exported_env", "shell_vars")

    def __init__(self, git_env: list[str], shell_git_vars: list[str]) -> None:
        self.command_env = list(git_env)
        self.exported_env = list(git_env)
        self.shell_vars = list(shell_git_vars)

    def assign_shell_vars(self, assignments: list[str]) -> None:
        for assignment in assignments:
            key, value = assignment.split("=", 1)
            if key in COMMIT_REPLAY_ENV_VARS:
                _set_replay_env(self.shell_vars, key, value)

    def export(self, token: str) -> None:
        key, separator, value = token.partition("=")
        if separator:
            if key not in COMMIT_REPLAY_ENV_VARS:
                return
            _set_replay_env(self.shell_vars, key, value)
        else:
            existing_value = _lookup_replay_env(self.shell_vars, key)
            if existing_value is None:
                return
            value = existing_value
        _set_replay_env(self.exported_env, key, value)
        _set_replay_env(self.command_env, key, value)

    def unexport(self, key: str) -> None:
        _unset_replay_env(self.exported_env, key)
        _unset_replay_env(self.command_env, key)

    def unset(self, key: str) -> None:
        _unset_replay_env(self.shell_vars, key)
        self.unexport(key)


def inherited_replay_env_from_process() -> list[str]:
    return [f"{key}={os.environ[key]}" for key in COMMIT_REPLAY_ENV_VARS if key in os.environ]


class ParseError(Exception):
    pass


class CommitSegmentResult(_StructValue):
    __slots__ = ("contexts", "persisted_git_env", "persisted_shell_git_vars")

    def __init__(
        self,
        contexts: list[CommitContext],
        persisted_git_env: list[str],
        persisted_shell_git_vars: list[str],
    ) -> None:
        self.contexts = contexts
        self.persisted_git_env = persisted_git_env
        self.persisted_shell_git_vars = persisted_shell_git_vars


def parse_commit_contexts(
    command: str,
    inherited_git_args: Optional[list[str]] = None,
    inherited_git_env: Optional[list[str]] = None,
    inherited_shell_git_vars: Optional[list[str]] = None,
    depth: int = 0,
    include_adds: bool = False,
) -> list[CommitContext]:
    """Return every commit in the command, including those in inline shell commands and substitutions.

    Environment changes reach the next segment only across `ENV_PERSISTING_CONTROL_TOKENS`. A commit that
    follows a `git add` carries it in `staging_steps`, or a `selection_error` when the add cannot be replayed.
    `include_adds` also returns each add as its own context, so an outer command can match it to a later commit.
    Raises ParseError for syntax it cannot read and for nesting deeper than 4.
    """
    # Cap recursion so pathological nesting can't hit Python's stack limit
    # and convert a ValueError into an uncaught RecursionError (which would
    # exit the interpreter non-zero and the shell would fail open).
    if depth > 4:
        raise ParseError("command substitution nesting too deep")

    contexts: list[CommitContext] = []
    if inherited_git_env is None:
        inherited_git_env = inherited_replay_env_from_process()
    if inherited_shell_git_vars is None:
        inherited_shell_git_vars = list(inherited_git_env)
    try:
        sanitized_command, substitutions = replace_command_substitutions(command)
        tokens = tokenize(sanitized_command)
    except ValueError as exc:
        raise ParseError(str(exc)) from exc

    def collect_contexts(found: list[CommitContext]) -> None:
        for context in found:
            if context.get("selection_mode") == "add":
                pending_adds.append(context)
                if include_adds:
                    contexts.append(context)
                continue
            if pending_adds and not include_adds:
                if any(
                    step.get("git_args") != context.get("git_args") or step.get("git_env") != context.get("git_env")
                    for step in pending_adds
                ):
                    context.update(
                        commit_selection_error("preceding git add uses a different repository or index context.")
                    )
                elif any(step.get("selection_error") for step in pending_adds):
                    context.update(commit_selection_error("preceding git add has unsupported or dynamic arguments."))
                else:
                    context["staging_steps"] = [step["pathspecs"] for step in pending_adds]
            contexts.append(context)

    pending_adds: list[CommitContext] = []
    current_git_env = list(inherited_git_env or [])
    current_shell_git_vars = list(inherited_shell_git_vars or [])
    used_placeholder_indexes: set[int] = set()
    for segment, separator in split_segments(tokens):
        segment_input_env = list(current_git_env)
        segment_input_shell_git_vars = list(current_shell_git_vars)
        for placeholder_index in extract_placeholder_indexes(segment):
            used_placeholder_indexes.add(placeholder_index)
            collect_contexts(
                parse_commit_contexts(
                    substitutions[placeholder_index],
                    inherited_git_args=inherited_git_args,
                    inherited_git_env=segment_input_env,
                    inherited_shell_git_vars=segment_input_shell_git_vars,
                    depth=depth + 1,
                    include_adds=True,
                )
            )
        segment_result = parse_commit_segment(
            segment,
            list(inherited_git_args or []),
            list(segment_input_env),
            list(segment_input_shell_git_vars),
            depth=depth,
        )
        collect_contexts(segment_result.contexts)
        if separator in ENV_PERSISTING_CONTROL_TOKENS:
            current_git_env = segment_result.persisted_git_env
            current_shell_git_vars = segment_result.persisted_shell_git_vars
        else:
            current_git_env = segment_input_env
            current_shell_git_vars = segment_input_shell_git_vars

    for placeholder_index, substitution in enumerate(substitutions):
        if placeholder_index in used_placeholder_indexes:
            continue
        remaining_contexts = parse_commit_contexts(
            substitution,
            inherited_git_args=inherited_git_args,
            inherited_git_env=inherited_git_env,
            inherited_shell_git_vars=inherited_shell_git_vars,
            depth=depth + 1,
            include_adds=True,
        )
        if any(context.get("selection_mode") == "add" for context in remaining_contexts) and any(
            context.get("selection_mode") != "add" for context in contexts
        ):
            contexts.append(
                commit_selection_error("git add ordering in a heredoc expansion cannot be replayed safely.")
            )
        collect_contexts(remaining_contexts)
    return contexts


def _apply_export(tokens: list[str], idx: int, replay_env: _ReplayEnvironment) -> int:
    idx += 1
    while idx < len(tokens):
        token = tokens[idx]
        if token == "--":
            idx += 1
            break
        if token == "-n":
            if idx + 1 < len(tokens):
                replay_env.unexport(tokens[idx + 1])
            idx += 2
            continue
        if token.startswith("-n"):
            replay_env.unexport(token[2:])
            idx += 1
            continue
        if _is_assignment(token) or re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", token):
            replay_env.export(token)
            idx += 1
            continue
        if token.startswith("-"):
            idx += 1
            continue
        break
    return idx


def _apply_unset(tokens: list[str], idx: int, replay_env: _ReplayEnvironment) -> int:
    unset_targets_variables = True
    idx += 1
    while idx < len(tokens):
        token = tokens[idx]
        if token == "--":
            idx += 1
            break
        if token in {"-f", "-n"}:
            unset_targets_variables = False
            idx += 1
            continue
        if token == "-v":
            unset_targets_variables = True
            idx += 1
            continue
        if token.startswith("-"):
            option_flags = token[1:]
            if "f" in option_flags or "n" in option_flags:
                unset_targets_variables = False
            elif "v" in option_flags:
                unset_targets_variables = True
            idx += 1
            continue
        if unset_targets_variables:
            replay_env.unset(token)
        idx += 1
    return idx


def _scan_git_globals(tokens: list[str], idx: int, git_args: list[str]) -> int:
    while idx < len(tokens):
        token = tokens[idx]
        redirection_tokens = _redirection_token_count(tokens, idx)
        if redirection_tokens:
            idx += redirection_tokens
            continue
        classification = classify_git_global_option(token)
        if classification == GIT_GLOBAL_END_OF_OPTIONS:
            idx += 1
            break
        if classification == GIT_GLOBAL_OPTION_WITH_VALUE:
            git_args.append(token)
            if idx + 1 < len(tokens):
                git_args.append(tokens[idx + 1])
            idx += 2
            continue
        if classification == GIT_GLOBAL_OPTION_FLAG:
            git_args.append(token)
            idx += 1
            continue
        if classification == GIT_GLOBAL_OPTION_AMBIGUOUS:
            # We cannot tell whether the next token is this option's value or
            # the subcommand, so refuse rather than let a commit hide behind it.
            raise ParseError(f"ambiguous git global option: {token}")
        # Command substitution between `git` and its subcommand expands to
        # unknown flags at runtime; keep scanning so a commit context is
        # emitted and the dynamic-repo-selection gate can block on the
        # retained placeholder.
        if token.startswith(COMMAND_SUBSTITUTION_PREFIX):
            git_args.append(token)
            idx += 1
            continue
        break
    return idx


def _parse_git_add(args: list[str]) -> CommitContext:
    add_args: list[str] = []
    after_separator = False
    error = False
    idx = 0
    while idx < len(args):
        arg = args[idx]
        redirection_tokens = _redirection_token_count(args, idx)
        if redirection_tokens:
            idx += redirection_tokens
            continue
        if COMMAND_SUBSTITUTION_PREFIX in arg or "$" in arg or "`" in arg:
            error = True
        if arg == "--":
            after_separator = True
        elif not after_separator and arg.startswith("-"):
            if arg not in {"-A", "--all", "-u", "--update", "-f", "--force"}:
                error = True
        add_args.append(arg)
        idx += 1
    add_context: CommitContext = {
        "selection_mode": "add",
        "pathspecs": add_args,
    }
    if error:
        add_context.update(commit_selection_error("unsupported git add arguments."))
    return add_context


def parse_commit_segment(
    tokens: list[str],
    git_args: list[str],
    git_env: list[str],
    shell_git_vars: list[str],
    depth: int = 0,
) -> CommitSegmentResult:
    """Model one command between control operators: its commit or add, and the environment it leaves behind.

    A leading `(` runs the command in a subshell, so its environment changes do not persist. A command that is
    not git, a shell, `export`, or `unset` yields no context. Raises ParseError for alias definitions and for
    git global options whose argument count is unknown.
    """
    idx = 0
    replay_env = _ReplayEnvironment(git_env, shell_git_vars)
    shell_env_persists = True

    while idx < len(tokens) and tokens[idx] in SHELL_KEYWORDS_WITH_SUBSHELL_CLOSE:
        if tokens[idx] == "(":
            shell_env_persists = False
        idx += 1

    assignment_start = idx
    while idx < len(tokens) and _is_assignment(tokens[idx]):
        idx += 1

    normalized = normalize_command_prefix(
        tokens[assignment_start:],
        inherited_environment=replay_env.command_env,
        inherited_repository_modifiers=list(git_args),
        shell_keywords_allowed=idx == assignment_start,
    )
    executable = normalized.executable
    if idx == len(tokens) or (
        normalized.shell_builtins_allowed and executable is not None and _basename_no_unescape(executable) == "export"
    ):
        replay_env.assign_shell_vars(tokens[assignment_start:idx])
    replay_env.command_env = _filter_environment_assignments(normalized.environment, COMMIT_REPLAY_ENV_VARS)
    git_args = normalized.repository_modifiers
    tokens = [executable, *normalized.arguments] if executable is not None else []

    def finish(contexts: list[CommitContext]) -> CommitSegmentResult:
        return CommitSegmentResult(
            contexts=contexts,
            persisted_git_env=replay_env.exported_env if shell_env_persists else git_env[:],
            persisted_shell_git_vars=replay_env.shell_vars if shell_env_persists else shell_git_vars[:],
        )

    if not tokens:
        return finish([])

    idx = 0
    while idx < len(tokens):
        base = _basename_no_unescape(tokens[idx])
        if base == "alias" and normalized.shell_builtins_allowed:
            raise ParseError("shell alias definitions are not supported")

        if base == "export" and normalized.shell_builtins_allowed:
            idx = _apply_export(tokens, idx, replay_env)
            continue

        if base == "unset" and normalized.shell_builtins_allowed:
            idx = _apply_unset(tokens, idx, replay_env)
            continue

        if base in SHELL_EXECUTABLES:
            nested_command = _extract_shell_inline_command(tokens[idx + 1 :])
            if nested_command is None:
                return finish([])
            return finish(
                parse_commit_contexts(
                    nested_command,
                    inherited_git_args=git_args,
                    inherited_git_env=replay_env.command_env,
                    inherited_shell_git_vars=list(replay_env.command_env),
                    depth=depth + 1,
                    include_adds=True,
                )
            )

        if base == "git":
            break
        return finish([])

    if idx >= len(tokens):
        return finish([])

    idx = _scan_git_globals(tokens, idx + 1, git_args)
    if idx >= len(tokens):
        return finish([])

    context: CommitContext = {"git_args": git_args, "git_env": replay_env.command_env}
    if tokens[idx] == "add":
        context.update(_parse_git_add(tokens[idx + 1 :]))
    elif tokens[idx] == "commit":
        context.update(parse_commit_selection(tokens[idx + 1 :]))
    else:
        return finish([])
    return finish([context])


def commit_contexts(command: str, parse_error_reason: str) -> list[CommitContext]:
    """Return commit contexts including any fail-closed parse errors."""
    result: list[CommitContext]
    try:
        result = parse_commit_contexts(command)
    except (ParseError, RecursionError, ValueError):
        result = [{"parse_error": parse_error_reason}]
    else:
        for context in result:
            if "selection_error" in context:
                continue
            if any(COMMAND_SUBSTITUTION_PREFIX in arg for arg in context.get("git_args", [])) or any(
                COMMAND_SUBSTITUTION_PREFIX in assignment.partition("=")[2] for assignment in context.get("git_env", [])
            ):
                context["selection_error"] = UNSAFE_REPO_SELECTION_REASON
    return result
