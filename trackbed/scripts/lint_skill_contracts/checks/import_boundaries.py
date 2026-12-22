"""Keep each skill's scripts independent of every other skill's scripts.

A skill script may load the standard library, files of its own skill, and the
shared library. Code that two skills need belongs in the shared library, so
that changing or removing one skill cannot break another.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path

from ..io import read_text, rel, resolve, skill_paths
from .types import CheckResult, LintContext

LABEL = "import boundaries"
ADVICE = "move code that several skills need into the shared library"
SHELL_SOURCE = re.compile(r"^\s*(?:source|\.)\s+(?P<path>\S.*)$")
NODE_LOAD = re.compile(r"""(?:\brequire\(|\bimport\(|\bfrom|^\s*import)\s*["'](?P<path>\.{1,2}/[^"']+)["']""")
PATH_CHANGES = ("sys.path", "spec_from_file_location", "run_path")


def imported_modules(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """Every top-level module name the file loads, at any depth. Relative imports stay inside the skill."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module.split(".")[0]


def loaded_paths(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """The literal parts, in source order, of each statement that changes where Python looks for modules."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt) or hasattr(node, "body"):
            continue
        if any(name in ast.unparse(node) for name in PATH_CHANGES):
            parts = [part for part in ast.walk(node) if isinstance(part, ast.Constant) and isinstance(part.value, str)]
            parts.sort(key=lambda part: (part.lineno, part.col_offset))
            yield node.lineno, "/".join(str(part.value) for part in parts)


def named_skill(path: str, skills: set[str]) -> str | None:
    """The skill whose folder a path goes through, or None."""
    parts = [part.strip("\"'") for part in path.split("/")]
    return next((part for part, after in pairwise(parts) if part in skills and after == "scripts"), None)


def python_problems(path: Path, library: Path, other_skills: set[str]) -> Iterator[tuple[int, str]]:
    try:
        tree = ast.parse(read_text(path))
    except SyntaxError as error:
        yield error.lineno or 1, f"cannot be parsed: {error.msg}"
        return
    for line, module in imported_modules(tree):
        if module in sys.stdlib_module_names:
            continue
        if any((folder / f"{module}.py").is_file() or (folder / module).is_dir() for folder in (path.parent, library)):
            continue
        yield (
            line,
            f"imports {module}, which is not in the standard library, this skill, or the shared library; {ADVICE}",
        )
    for line, literal in loaded_paths(tree):
        if skill := named_skill(literal, other_skills):
            yield line, f"loads modules from the {skill} skill; {ADVICE}"


def shell_problems(path: Path, other_skills: set[str]) -> Iterator[tuple[int, str]]:
    for line, text in enumerate(read_text(path).splitlines(), start=1):
        source = SHELL_SOURCE.match(text)
        if source and (skill := named_skill(source["path"], other_skills)):
            yield line, f"sources a file of the {skill} skill; {ADVICE}"


def node_problems(path: Path, library: Path, skill_dir: Path) -> Iterator[tuple[int, str]]:
    for line, text in enumerate(read_text(path).splitlines(), start=1):
        for load in NODE_LOAD.finditer(text):
            target = (path.parent / load["path"]).resolve()
            if not any(target.is_relative_to(folder) for folder in (skill_dir, library)):
                yield line, f"loads {load['path']}, which is outside this skill and the shared library; {ADVICE}"


def check_import_boundaries(context: LintContext) -> CheckResult:
    result = CheckResult()
    config = context.registry.get("import_boundaries")
    if config is None:
        return result
    pattern = config.get("skill_glob") if isinstance(config, dict) else None
    library_path = config.get("shared_library") if isinstance(config, dict) else None
    if not isinstance(pattern, str) or not pattern or not isinstance(library_path, str) or not library_path:
        result.failures.append(f"{LABEL}: skill_glob and shared_library must be non-empty paths")
        return result
    library = resolve(context.root, library_path)
    if not library.is_dir():
        result.failures.append(f"{LABEL}: {library_path} is not a directory")
        return result

    skill_dirs = [path.parent.resolve() for path in skill_paths(context.root, pattern)]
    names = {folder.name for folder in skill_dirs}
    for skill_dir in skill_dirs:
        others = names - {skill_dir.name}
        for path in sorted((skill_dir / "scripts").rglob("*")):
            if path.suffix == ".py":
                problems = python_problems(path, library, others)
            elif path.suffix == ".sh":
                problems = shell_problems(path, others)
            elif path.suffix in {".js", ".mjs", ".cjs"}:
                problems = node_problems(path, library, skill_dir)
            else:
                continue
            result.failures.extend(
                f"{LABEL}: {rel(path, context.root.resolve())}:{line} {problem}" for line, problem in problems
            )
    return result
