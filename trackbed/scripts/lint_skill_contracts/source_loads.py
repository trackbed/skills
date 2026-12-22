"""Find which files load a source, so a lookup can follow a shared library to its users.

A file loads another when it imports it in Python, requires or imports it in
Node, or names a file of a `lib/` folder, as shell scripts do to source or run
one. The scan reads lines instead of parsing, because it also runs on Python
versions older than the syntax some sources use. It does not see a path built at
run time or a relative Python import: a package's modules load each other that
way, and its own suites already cover them.

scripts/changed-tests.py uses this to select suites.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

SOURCE_DIRS = ("scripts", "hooks", "skills", "evals", "tests")
SOURCE_SUFFIXES = (".py", ".sh", ".js", ".mjs")
PYTHON_IMPORT = re.compile(
    r"^[ \t]*(?:from[ \t]+(?P<package>\w[\w.]*)[ \t]+import[ \t]+(?P<names>\([^)]*\)|[^\n]+)"
    r"|import[ \t]+(?P<modules>[^\n]+))",
    re.MULTILINE,
)
NODE_LOAD = re.compile(r"""(?:\brequire\(|\bimport\(|\bfrom|^[ \t]*import)\s*["'](\.{1,2}/[^"']+)["']""", re.MULTILINE)
# `$SCRIPT_DIR/lib/x.sh`, `$SCRIPT_LIB/x.sh`, and, inside a library, `$script_dir/x.sh`.
LIBRARY_FILE = re.compile(r"(?i)(?P<folder>lib|script_dir)/(?P<name>[\w-]+\.(?:sh|py|js))\b")


def python_targets(text: str, folder: Path, plugin_root: Path) -> Iterator[Path]:
    """The files that absolute imports resolve to, from the folders the plugin puts on `sys.path`."""
    roots = (folder, plugin_root / "scripts" / "lib", plugin_root / "scripts", plugin_root / "hooks" / "lib")
    for match in PYTHON_IMPORT.finditer(text):
        package = match["package"]
        if package:
            modules = [f"{package}.{name}" for name in re.findall(r"\w+", re.sub(r"#[^\n]*", "", match["names"]))]
            modules.append(package)
        else:
            modules = [name.split()[0] for name in match["modules"].split("#")[0].split(",") if name.strip()]
        for module in modules:
            candidates = [root.joinpath(*module.split(".")).with_suffix(".py") for root in roots]
            target = next((candidate for candidate in candidates if candidate.is_file()), None)
            if target is not None:
                yield target


def node_targets(text: str, folder: Path) -> Iterator[Path]:
    """The files that relative `require` and `import` paths resolve to."""
    for load in NODE_LOAD.findall(text):
        for target in (folder / load, folder / f"{load}.js"):
            if target.is_file():
                yield target.resolve()
                break


def library_targets(text: str, folder: Path, plugin_root: Path) -> Iterator[Path]:
    """The library files the text names by path."""
    libraries = (plugin_root / "scripts" / "lib", plugin_root / "hooks" / "lib")
    for match in LIBRARY_FILE.finditer(text):
        for library in libraries if match["folder"].lower() == "lib" else (folder,):
            if (library / match["name"]).is_file():
                yield library / match["name"]


def source_loaders(root: Path, plugin: str) -> dict[str, set[str]]:
    """Map each plugin source to the plugin files that load it, as repository-relative paths."""
    root = root.resolve()
    plugin_root = root / plugin
    loaders: dict[str, set[str]] = {}
    for directory in SOURCE_DIRS:
        for path in (plugin_root / directory).rglob("*"):
            if path.suffix not in SOURCE_SUFFIXES or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            targets: list[Path] = []
            if path.suffix == ".py":
                targets += python_targets(text, path.parent, plugin_root)
            elif path.suffix != ".sh":
                targets += node_targets(text, path.parent)
            # Suites and their helpers name library files in fixtures without loading them.
            if directory != "tests":
                targets += library_targets(text, path.parent, plugin_root)
            loader = path.relative_to(root).as_posix()
            for target in targets:
                if target != path and target.is_relative_to(root):
                    loaders.setdefault(target.relative_to(root).as_posix(), set()).add(loader)
    return loaders


def reached(loaders: dict[str, set[str]], path: str, *, only_under: str = "") -> list[str]:
    """Every file that loads path, directly or through others, sorted.

    `only_under` names the folder whose files the search continues from. It returns a loader elsewhere
    without following it.
    """
    seen: set[str] = set()
    queue = [path]
    while queue:
        for loader in loaders.get(queue.pop(), set()) - seen - {path}:
            seen.add(loader)
            if PurePosixPath(loader).is_relative_to(only_under):
                queue.append(loader)
    return sorted(seen)
