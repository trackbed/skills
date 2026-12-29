"""Find which Bats suites run a script, so a script's coverage needs no hand-kept entry.

A suite covers a script when one of its lines runs or sources the file, or a
copy of it that the suite makes. Naming the script is not enough: guidance
suites quote a script's path to check how a skill calls it, and others only
read, copy, or syntax-check the file. A suite also covers what the scripts it
runs go on to run, source, or import.

The scan reads lines instead of parsing Bash. It follows a path from
`$BATS_TEST_DIRNAME` through the suite's variables, and reads a relative path
from the plugin or the repository, where suites change to. In a suite it does
not resolve `$CLAUDE_PLUGIN_ROOT`, because quoted skill text spells paths that
way. It misses a path built at run time. `path_suites` in
config/coverage-production-sources.json records those.

scripts/coverage-gate.py uses this to reject a script no suite runs, and
scripts/changed-tests.py to select suites.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import cache
from os.path import normpath
from pathlib import Path

from .source_loads import source_loaders

SCRIPT_SUFFIXES = (".sh", ".py", ".js", ".mjs")
SHELL_DIRS = ("scripts", "hooks", "skills", "evals")

CONTINUATION = re.compile(r"\\\n\s*")
COMMENT = re.compile(r"^\s*#.*$", re.MULTILINE)
OWN_FOLDER = re.compile(r"""\$\(\s*dirname\s+(?:--\s+)?"?\$(?:\{BASH_SOURCE\[0\]\}|\{?0\}?)"?\s*\)""")
# `$(cd "$BATS_TEST_DIRNAME/.." && pwd -P)` names the directory it changes to.
DIRECTORY = re.compile(r'\$\(\s*cd\s+(?:-P\s+)?(?:--\s+)?"?([^"&;()]+?)"?\s*&&\s*pwd(?:\s+-P)?\s*\)')
LOADED_HELPER = re.compile(r"""^\s*load\s+["']?([\w/.-]+)""", re.MULTILINE)
ASSIGNMENT = re.compile(r"""(?<![\w$-])([A-Za-z_]\w*)=(?:"([^"\n]*)"|([^\s"'();]+))""")
LOOP = re.compile(r"\bfor\s+(\w+)\s+in\s+([^;\n]*)")
COPY = re.compile(r"^\s*(?:cp|ln)\s+(?:-\w+\s+)*([^&|;\n]*)", re.MULTILINE)
WORD = re.compile(r'"([^"\n]*)"|([^\s"\';&|()<>]+)')
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
# ShellCheck's directive names the sourced file, relative to the script, when the line itself builds the path.
SOURCED = re.compile(r"^\s*# shellcheck source=(\S+)\n[^#\n]*?(?<!\S)(?:source|\.)\s", re.MULTILINE)
# Marks a variable the scan cannot resolve, so its paths match only copies made through the same variable.
UNKNOWN = "\0"
MAX_VALUES = 8

REFERENCE = re.compile(
    r"""(?<![^\s"'`;()<>|&=])[^\s"'`;()<>|&=]*\$\{?\w+\}?[^\s"'`;()<>|&]*"""
    r"""|(?<![\w"'`/$}.-])(?:[\w.:-]+/)+[\w.-]+\.(?:sh|py|m?js)\b"""
)
INLINE_SHELL = re.compile(r"""(\s-\w*c\s+)'([^']*)'""")
POSITIONAL = re.compile(r"\$(?:(\d)|\{(\d)\}|(@))")
ARGUMENT = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|[^\s"'])+\s+""")
SEPARATOR = re.compile(r"&&|\|\|?|;|(?<![<>])&(?!>)|\{(?=\s)")
# What can stand between the start of a command and the program it runs.
PREFIX = re.compile(
    r"""(?:(?:run|env|command|exec|if|while|until|then|do|else|!)(?=\s)|-u\s+\w+|--?[\w-]+"""
    r"""|[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|[^\s"']*))\s+"""
)
INTERPRETER = re.compile(r'"?(?:source|\.|[\w./${]*(sh|node|python3?)(?:[\d.]+|_\w+)?\}?)"?\s+', re.IGNORECASE)
OPTIONS = re.compile(r"(?:(?:-O\s+\w+|--emulate\s+\w+|[-+][\w-]+)\s+)*")
SYNTAX_CHECK = {"sh": re.compile(r"(?:^|\s)-[a-z]*n[a-z]*\s", re.I), "node": re.compile(r"(?:^|\s)(?:-c|--check)\s")}
# The words of an inline shell command up to its code. A wrapper such as a suite's own `run_with_env` can come first.
INLINE_BODY = re.compile(r"""(?:^|\s)"?[\w./${]*sh(?:[\d.]+|_\w+)?\}?"?\s+(?:[-+][\w-]+\s+)*-\w*c\s+""", re.IGNORECASE)
HEREDOC = re.compile(r"""(?<!<)<<(-?)\s*(["']?)([A-Za-z_]\w*)\2(?!\w)""")
SUBSTITUTION = re.compile(r"(?<!\\)\$\((?:[^()]|\([^()]*\))*\)")


def command_before(line: str) -> str | None:
    """The start of the command that is still open where `line` ends, or None inside a comment or literal text.

    A command that ends in an open quote has only that quote character after its last word.
    """
    # Each open `"`, `(`, or backtick, with the position where its text starts.
    opened = [("", 0)]
    index = 0
    while index < len(line):
        kind, start = opened[-1]
        char = line[index]
        width = 1
        if char == "\\":
            width = 2
        elif char == '"':
            if kind == '"':
                opened.pop()
            else:
                opened.append(('"', index + 1))
        elif char == "`":
            if kind == "`":
                opened.pop()
            else:
                opened.append(("`", index + 1))
        elif line.startswith("$(", index):
            opened.append(("(", index + 2))
            width = 2
        elif kind != '"':
            separator = SEPARATOR.match(line, index)
            if char == "'":
                end = line.find("'", index + 1)
                if end < 0:
                    shell = inline_shell(line[start:index])
                    return command_before(line[index + 1 :]) if shell is not None else None
                width = end + 1 - index
            elif char == "#" and (index == 0 or line[index - 1].isspace()):
                return None
            elif char == "(":
                opened.append(("(", index + 1))
            elif char == ")" and kind == "(":
                opened.pop()
            elif separator or char == ")":
                width = len(separator[0]) if separator else 1
                opened[-1] = (kind, index + width)
        index += width
    kind, start = opened[-1]
    if kind != '"':
        return line[start:].lstrip()
    if start < len(line):
        outer = line[opened[-2][1] : start - 1]
        return command_before(line[start:]) if inline_shell(outer) is not None else None
    return line[opened[-2][1] :].lstrip()


def program(command: str) -> tuple[str, str] | None:
    """The kind of interpreter that a command starts, and the text after its name."""
    command = without_prefix(command.lstrip())
    interpreter = INTERPRETER.match(command)
    return ((interpreter[1] or "").lower(), command[interpreter.end() :]) if interpreter else None


def without_prefix(command: str) -> str:
    while (prefix := PREFIX.match(command)) is not None:
        command = command[prefix.end() :]
    return command


def inline_shell(command: str) -> str | None:
    """The text after `-c` in a command that gives a shell its code inline, such as `bash -c 'code' name`."""
    start = INLINE_BODY.search(command)
    return command[start.end() :] if start else None


def runs_next(before: str) -> bool:
    """Whether the path that follows `before` on a line is run or sourced, instead of passed as data."""
    command = command_before(before)
    if command is None:
        return False
    inline = inline_shell(command)
    if inline and inline.startswith("'"):
        body, _, arguments = inline[1:].partition("'")
        position = len(ARGUMENT.findall(arguments.lstrip()))
        # The first argument is `$0`. A `"$@"` in place of a program runs the argument after it.
        return any(
            int(argument[1] or argument[2] or 1) == position and runs_next(body[: argument.start()])
            for argument in POSITIONAL.finditer(body)
        )
    if without_prefix(command) in ("", '"'):
        return True
    found = program(command)
    if found is None:
        return False
    kind, options = found[0], found[1].rstrip('"')
    check = SYNTAX_CHECK.get(kind)
    return bool(OPTIONS.fullmatch(options) and not (check and check.search(options)))


def without_heredoc_data(text: str) -> str:
    """The text without the lines that a heredoc passes as data. A shell runs its heredoc, so that one stays."""
    kept: list[str] = []
    rest = text.split("\n")
    index = 0
    while index < len(rest):
        line = rest[index]
        index += 1
        kept.append(line)
        for heredoc in HEREDOC.finditer(line):
            command = command_before(line[: heredoc.start()])
            remaining = [later.lstrip("\t") if heredoc[1] else later for later in rest[index:]]
            end = index + remaining.index(heredoc[3]) if heredoc[3] in remaining else None
            if command is None or end is None:
                continue
            found = program(f"{command} ")
            body = rest[index:end]
            if found and found[0] == "sh" and OPTIONS.fullmatch(found[1].lstrip()):
                kept.extend(body)
            elif not heredoc[2]:
                kept.extend(match.replace("\n", ";") for match in SUBSTITUTION.findall("\n".join(body)))
            index = end + 1
    return "\n".join(kept)


def shell_code(text: str, folder: Path) -> str:
    """The text with one command per line, no comments or heredoc data, and directory lookups spelled as paths."""
    code = CONTINUATION.sub(" ", COMMENT.sub("", without_heredoc_data(text)))
    code = INLINE_SHELL.sub(lambda match: match[0].replace("\n", ";"), code)
    return DIRECTORY.sub(r"\1", OWN_FOLDER.sub(lambda _: str(folder), code))


class ShellFile:
    """The variables and file copies of one suite or script, used to resolve the paths it runs."""

    def __init__(self, path: Path, plugin_root: Path, helper_code: Callable[[Path, Path], str]) -> None:
        self.bases = (plugin_root, plugin_root.parent)
        text = path.read_text(encoding="utf-8", errors="replace")
        self.code = shell_code(text, path.parent)
        self.sourced = {(path.parent / name).resolve() for name in SOURCED.findall(text)}
        self.values: dict[str, list[str]] = {}
        # A loaded helper gives the suite variables. What its functions run counts only for its own tests.
        helpers = [path.parent / f"{name}.bash" for name in LOADED_HELPER.findall(text)]
        loaded = [helper_code(file, path.parent) for file in helpers if file.is_file()]
        for code in (self.code, *loaded):
            for name, quoted, bare in ASSIGNMENT.findall(code):
                self.values.setdefault(name, []).append(quoted or bare)
        for name, words in LOOP.findall(self.code):
            self.values.setdefault(name, []).extend(quoted or bare for quoted, bare in WORD.findall(words))
        self.values["BATS_TEST_DIRNAME"] = [str(path.parent)]
        self.values["CLAUDE_PLUGIN_ROOT"] = [] if path.suffix == ".bats" else [str(plugin_root)]
        self.copies: dict[str, str] = {}
        for words in COPY.findall(self.code):
            *sources, target = [quoted or bare for quoted, bare in WORD.findall(words)] or [""]
            for source in sources:
                self.copy(source, target)

    def expand(self, text: str, seen: frozenset[str] = frozenset()) -> set[str]:
        """Every value the text can have, with unresolved variables marked."""
        variable = VARIABLE.search(text)
        if variable is None:
            return {text}
        name = variable[1] or variable[2]
        heads: set[str] = set()
        if name not in seen:
            for value in self.values.get(name, []):
                heads |= self.expand(value, seen | {name})
        if not heads or len(heads) > MAX_VALUES:
            heads = {UNKNOWN + name}
        tails = self.expand(text[variable.end() :], seen)
        return {text[: variable.start()] + head + tail for head in heads for tail in tails}

    def locate(self, path: str) -> Path | None:
        """The existing file or folder at an expanded path."""
        if UNKNOWN in path:
            return None
        return next((base / path for base in self.bases if (base / path).exists()), None)

    def copy(self, source: str, target: str) -> None:
        for path in self.expand(source):
            original = self.locate(normpath(path))
            for place in self.expand(target) if original else ():
                name = f"{place}/{Path(path).name}" if place.endswith("/") else place
                self.copies[normpath(name)] = str(original)

    def files(self, reference: str) -> Iterator[Path]:
        """The files a reference names, following a copy back to the file it was made from."""
        for value in self.expand(reference):
            path = normpath(value)
            for place, original in self.copies.items():
                if path == place or path.startswith(f"{place}/"):
                    path = original + path[len(place) :]
                    break
            file = self.locate(path)
            if file is not None and file.is_file():
                yield file

    def runs(self) -> set[Path]:
        """The scripts that the file's own lines run or source."""
        return {file for file in self.sourced if file.is_file()} | {
            file
            for line in self.code.split("\n")
            for reference in REFERENCE.finditer(line)
            if runs_next(line[: reference.start()])
            for file in self.files(reference[0])
            if file.suffix in SCRIPT_SUFFIXES
        }


@dataclass(frozen=True)
class ScriptSuites:
    """The sorted Bats suites that run each source."""

    direct: dict[str, list[str]]
    # Adds the suites that reach the source through another script.
    covering: dict[str, list[str]]


def script_suites(root: Path, plugin: str, loaders: dict[str, set[str]] | None = None) -> ScriptSuites:
    """Find the Bats suites that run each source, by repository-relative path.

    `loaders` is the map from `source_loads.source_loaders`, when the caller already has it.
    """
    root = root.resolve()
    plugin_root = root / plugin

    @cache
    def helper_code(file: Path, folder: Path) -> str:
        return shell_code(file.read_text("utf-8"), folder)

    def scan(files: Iterable[Path]) -> dict[str, set[str]]:
        return {
            path.relative_to(root).as_posix(): {
                file.relative_to(root).as_posix()
                for file in ShellFile(path, plugin_root, helper_code).runs()
                if file.is_relative_to(root)
            }
            for path in files
            if path.is_file()
        }

    uses = scan(path for folder in SHELL_DIRS for path in (plugin_root / folder).rglob("*.sh"))
    # The loads of a shell file come from the stricter scan above, because `source_loads` also counts a mention.
    for source, users in (source_loaders(root, plugin) if loaders is None else loaders).items():
        for loader in users if not source.endswith(".sh") else ():
            uses.setdefault(loader, set()).add(source)

    found = ScriptSuites({}, {})
    for suite, sources in sorted(scan((plugin_root / "tests").glob("*.bats")).items()):
        covered: set[str] = set()
        queue = list(sources)
        while queue:
            source = queue.pop()
            if source not in covered:
                covered.add(source)
                queue.extend(uses.get(source, ()))
        for source in sources:
            found.direct.setdefault(source, []).append(suite)
        for source in covered:
            found.covering.setdefault(source, []).append(suite)
    return found


def matches(path: str, patterns: Iterable[str]) -> bool:
    """Whether an inventory entry names the path or is a pattern that matches it. `*` includes subdirectories."""
    return any(fnmatchcase(path, pattern) for pattern in patterns)
