"""Require a docstring on every long Python function.

A long function hides its rules and failure behavior in its body. The docstring
says what it returns and what it refuses, so a reader can decide without reading
the whole function.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from ..io import read_text, rel, skill_paths
from .file_sizes import text_items
from .types import CheckResult, LintContext

LABEL = "function docs"


def undocumented(tree: ast.AST, min_lines: int) -> Iterator[tuple[int, str, int]]:
    """The line, name, and length of each function that is long enough to need a docstring and has none."""
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length >= min_lines and not ast.get_docstring(node):
                yield node.lineno, node.name, length


def check_function_docs(context: LintContext) -> CheckResult:
    result = CheckResult()
    config = context.registry.get("function_docs")
    if config is None:
        return result
    globs = text_items(config.get("globs")) if isinstance(config, dict) else None
    min_lines = config.get("min_lines") if isinstance(config, dict) else None
    if not globs or type(min_lines) is not int or min_lines < 1:
        result.failures.append(f"{LABEL}: globs must be non-empty paths and min_lines a positive integer")
        return result

    for path in sorted({path for pattern in globs for path in skill_paths(context.root, pattern)}):
        relative = rel(path, context.root)
        try:
            tree = ast.parse(read_text(path))
        except SyntaxError as error:
            result.failures.append(f"{LABEL}: {relative}:{error.lineno or 1} cannot be parsed: {error.msg}")
            continue
        for line, name, length in sorted(undocumented(tree, min_lines)):
            result.failures.append(
                f"{LABEL}: {relative}:{line} {name} has {length} lines and no docstring; say what it returns "
                "and when it fails, or split it"
            )
    return result
