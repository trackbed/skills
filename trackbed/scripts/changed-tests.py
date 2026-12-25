#!/usr/bin/env python3
"""Find changed files for test selection and formatting.

  python3 changed-tests.py [--base REF]
  python3 changed-tests.py --suites-for PATH ...
  python3 changed-tests.py [--base REF] --list-changed -- PATHSPEC ...

The changed files are those that differ from the merge base with REF (default
origin/main), plus staged, unstaged, and untracked files. When REF does not
resolve, only uncommitted and untracked files count. Formatting uses the same
fallback when Git cannot find a common ancestor. Test selection keeps deleted
and renamed-away paths. The formatter list emits NUL-delimited paths matching
the supplied Git pathspecs and keeps only existing files with eligible changes.

In test mode the script prints each selected suite with the files and rules that selected it,
lists the changed files no rule maps so the user can choose a suite, then runs
the Node, Python, and Bats suites from the plugin directory. It exits 0 when
nothing ran or every runner passed, and 1 when a runner failed.

--suites-for prints the suites that cover the given files with the same rules,
without comparing anything or running a test. Paths may be absolute or relative
to the repository, the plugin, or the working directory. It exits 1 when no
suite covers one of them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from lint_skill_contracts.skill_suites import SuiteInventory

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PLUGIN_ROOT.parent
INVENTORY = Path("config") / "coverage-production-sources.json"
RUNNERS = ("node", "python", "bats")


class Run(Protocol):
    """The part of `subprocess.run` that `main` uses to start a suite."""

    def __call__(
        self, args: Sequence[str], /, *, cwd: Path
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]: ...


def git_paths(repo_root: Path, *args: str) -> list[str]:
    result = subprocess.run(["git", "-C", str(repo_root), *args], check=True, stdout=subprocess.PIPE)
    return [os.fsdecode(path) for path in result.stdout.split(b"\0") if path]


def changed_files(
    base: str, repo_root: Path, *, format_pathspecs: Sequence[str] | None = None
) -> tuple[list[str], bool]:
    """Return changed paths and whether base resolved.

    Tests map deleted and renamed-away paths too. Formatters use Git's added,
    copied, modified and renamed destinations, plus non-ignored untracked paths.
    A committed candidate may have since been deleted from the working tree.
    """
    git = ["git", "-C", str(repo_root)]
    base_commit = f"{base}^{{commit}}"
    probe = subprocess.run(
        [*git, "rev-parse", "--verify", "--quiet", base_commit],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE if format_pathspecs is None else None,
    )
    has_base = probe.returncode == 0
    committed_diff: tuple[str, ...]
    if not has_base:
        committed_diff = ()
    elif format_pathspecs is None:
        committed_diff = (f"{base}...HEAD",)
    else:
        merge_base = subprocess.run([*git, "merge-base", base_commit, "HEAD"], stdout=subprocess.PIPE, text=True)
        if merge_base.returncode == 1:
            print(f"format: no merge base for {base} and HEAD. Only local and untracked files count.", file=sys.stderr)
            committed_diff = ()
        else:
            merge_base.check_returncode()
            committed_diff = (merge_base.stdout.strip(), "HEAD")

    diff_option = "--no-renames" if format_pathspecs is None else "--diff-filter=ACMR"
    pathspecs = ("--", *(format_pathspecs or ()))
    paths: set[str] = set()
    # An unstaged edit can undo a staged one. A single diff against HEAD misses both.
    comparisons = [("--cached",), ()]
    if committed_diff:
        comparisons.append(committed_diff)
    for comparison in comparisons:
        paths.update(git_paths(repo_root, "diff", "--name-only", "-z", diff_option, *comparison, *pathspecs))
    paths.update(git_paths(repo_root, "ls-files", "-z", "--others", "--exclude-standard", *pathspecs))
    if format_pathspecs is not None:
        paths = {path for path in paths if (repo_root / path).exists()}
    return sorted(paths), has_base


def runner_for(path: str, plugin: str) -> str | None:
    """Name the runner for a test file, or None when path is not a runnable test."""
    file = PurePosixPath(path)
    tests = PurePosixPath(plugin, "tests")
    if file.parent == tests and file.suffix == ".bats":
        return "bats"
    if file.parent == tests / "node" and file.name.endswith(".test.js"):
        return "node"
    if file.name.startswith("test_") and file.suffix == ".py":
        maintenance = file.parts[:2] == (".agents", "skills") and file.parent.name == "scripts"
        if file.parent == tests / "python" or maintenance:
            return "python"
    return None


def name_matches(path: str, plugin: str) -> list[str]:
    """Return the unit tests a source would be paired with by name."""
    file = PurePosixPath(path)
    if file.parts[0] not in (plugin, ".agents"):
        return []
    if file.suffix == ".js":
        return [f"{plugin}/tests/node/{file.stem}.test.js"]
    if file.suffix == ".py":
        name = f"test_{file.stem.replace('-', '_')}.py"
        return [f"{plugin}/tests/python/{name}", str(file.parent / name)]
    return []


def existing(candidates: Sequence[tuple[str, str]], repo_root: Path, plugin: str) -> list[tuple[str, str]]:
    """Drop candidate suites that no runner starts or that are gone from the working tree."""
    return [(suite, rule) for suite, rule in candidates if runner_for(suite, plugin) and (repo_root / suite).is_file()]


def is_source(path: str, plugin: str) -> bool:
    """Whether the file is code outside the shared resources, whose suites the inventory and the loads give."""
    return path.endswith((".py", ".js", ".mjs", ".sh")) and not path.startswith(f"{plugin}/shared/")


class SuiteRules:
    """The rules that map one file to candidate suites, with the lookups they share across files."""

    def __init__(self, paths: Sequence[str], inventory: SuiteInventory, repo_root: Path, plugin: str) -> None:
        from lint_skill_contracts.script_suites import matches, script_suites
        from lint_skill_contracts.skill_suites import skill_of, skill_suites, tests_of_skill_code
        from lint_skill_contracts.source_loads import source_loaders

        self.inventory = inventory
        self.repo_root = repo_root
        self.plugin = plugin
        self.library = f"{plugin}/scripts/lib/"
        self.skill_of = skill_of
        skills = {skill for path in paths if (skill := skill_of(path, plugin)) is not None}
        self.covering = skill_suites(repo_root, inventory, plugin, skills)
        self.matches = matches
        self.unmeasured = [*inventory["javascript"]["contract_only"], *inventory["python"]["contract_only"]]
        self.unmeasured += inventory["javascript"].get("excluded", {})
        self.loaders = source_loaders(repo_root, plugin, paths)
        self.running = script_suites(repo_root, plugin, self.loaders)
        self.skill_code_tests = tests_of_skill_code(repo_root, inventory, plugin)

    def loading_tests(self, path: str) -> list[str]:
        """The test files that load the file, directly or through a test helper. `existing` drops the helpers."""
        from lint_skill_contracts.source_loads import reached

        return reached(self.loaders, path, only_under=f"{self.plugin}/tests")

    def skill_code_suites(self, path: str, *, script_only: bool = False) -> list[str]:
        """The test files that run the code of the skill that holds the file.

        `script_only` keeps those that name the script, themselves or in a helper they load. When none does,
        the skill's other tests may still run it, so all of them stay.
        """
        tests = self.skill_code_tests.get(self.skill_of(path, self.plugin) or "", set())
        name, stem = re.escape(PurePosixPath(path).name), re.escape(PurePosixPath(path).stem)
        named = re.compile(rf"""(?<![\w-]){name}\b|\b(?:import|from)[ \t]+{stem}\b|["']{stem}["']""")
        every: set[str] = set()
        naming: set[str] = set()
        for test in tests:
            loading = self.loading_tests(test)
            every.update((test, *loading))
            if script_only:
                direct = [file for file in (test, *loading) if named.search((self.repo_root / file).read_text("utf-8"))]
                naming.update((test, *loading) if test in direct else direct)
        return sorted(naming or every)

    def mapped(self, path: str) -> list[tuple[str, str]]:
        """The suites that run the file, and those that the inventory or the file's name gives."""
        candidates = [
            (suite, "path entry")
            for pattern, suites in self.inventory.get("path_suites", {}).items()
            if self.matches(path, [pattern])
            for suite in suites
        ]
        # The suites of a measured module's users stay out, because native coverage already checks the module.
        follow = path.endswith(".sh") or self.matches(path, self.unmeasured)
        running = self.running.covering if follow else self.running.direct
        candidates += [(suite, "runs the script") for suite in running.get(path, [])]
        # Coverage discovery skips package markers, so they are not measured sources.
        if not follow and PurePosixPath(path).name != "__init__.py":
            for suite, patterns in self.inventory.get("measured_suites", {}).items():
                if self.matches(path, patterns):
                    candidates.append((suite, "measured source"))
        candidates += [(suite, "name match") for suite in name_matches(path, self.plugin)]
        return candidates

    def loading(self, path: str) -> list[tuple[str, str]]:
        """The suites that load the file, and for a shared library also those of each script that uses it."""
        from lint_skill_contracts.source_loads import reached

        candidates = [(suite, "loads the file") for suite in self.loading_tests(path)]
        if path.startswith(self.library):
            for user in reached(self.loaders, path):
                rule = f"used by {user.removeprefix(f'{self.plugin}/')}"
                suites = [suite for suite, _ in self.mapped(user)]
                suites += self.skill_code_suites(user, script_only=True)
                suites += self.loading_tests(user)
                candidates += [(suite, rule) for suite in suites]
        return candidates

    def candidates(self, path: str) -> list[tuple[str, str]]:
        """Every candidate for the file. The loading rules add only suites the others did not give."""
        skill = self.skill_of(path, self.plugin) or ""
        found = [(suite, "skill contract") for suite in self.covering.get(skill, [])]
        found += self.mapped(path)
        chosen = {suite for suite, _ in found}
        code_suites = [(suite, "skill code") for suite in self.skill_code_suites(path)]
        for suite, rule in code_suites + self.loading(path):
            if suite not in chosen:
                chosen.add(suite)
                found.append((suite, rule))
        return found


def select_suites(
    paths: Sequence[str], inventory: SuiteInventory, repo_root: Path, plugin: str
) -> tuple[dict[str, list[str]], list[str]]:
    """Map changed paths to existing suites with their reasons, plus the paths nothing maps.

    Suites that name a file's path cover it. For a source that rule is the last resort, because the other
    rules map sources more precisely and guidance suites name a script to check how a skill calls it.
    """
    from lint_skill_contracts.skill_suites import skill_of, suites_naming

    rules = SuiteRules(paths, inventory, repo_root, plugin)
    naming = suites_naming(repo_root, plugin, [path for path in paths if skill_of(path, plugin) is None])
    selected: dict[str, list[str]] = {}
    unmapped: list[str] = []
    for path in paths:
        is_test = runner_for(path, plugin) is not None
        candidates = [(path, "changed test")] if is_test else rules.candidates(path)
        found = existing(candidates, repo_root, plugin)
        if not is_test and not (found and is_source(path, plugin)):
            chosen = {suite for suite, _ in found}
            found += [(suite, "names the path") for suite in naming.get(path, []) if suite not in chosen]
        # A deleted test file selects nothing, but it is not an unmapped change.
        if not found and not is_test:
            unmapped.append(path)
        for suite, rule in found:
            selected.setdefault(suite, []).append(f"{path} ({rule})")
    return dict(sorted(selected.items())), unmapped


def runner_commands(suites: Sequence[str], repo_root: Path, plugin_root: Path) -> list[tuple[str, list[str]]]:
    """Build the runner commands, run from the plugin directory.

    Node and Bats get one command each. Python gets one `unittest discover` per file,
    because maintenance-skill tests outside the plugin directory cannot be imported
    through `python3 -m unittest <path>`.
    """
    plugin = plugin_root.name
    grouped: dict[str, list[str]] = {runner: [] for runner in RUNNERS}
    for suite in sorted(suites):
        runner = runner_for(suite, plugin)
        if runner:
            grouped[runner].append(os.path.relpath(repo_root / suite, plugin_root))
    commands: list[tuple[str, list[str]]] = []
    if grouped["node"]:
        commands.append(("node", ["node", "--test", *grouped["node"]]))
    for test in grouped["python"]:
        directory, name = os.path.split(test)
        commands.append(("python", ["python3", "-m", "unittest", "discover", "-s", directory, "-p", name]))
    if grouped["bats"]:
        commands.append(("bats", ["bats", *grouped["bats"]]))
    return commands


def print_suites(suites: dict[str, list[str]], unmapped: Sequence[str], repo_root: Path, plugin_root: Path) -> None:
    """Print each suite relative to the plugin with the reasons it was selected, then the files nothing maps."""
    if suites:
        print(f"Selected suites: {len(suites)}")
        for suite, reasons in suites.items():
            print(f"  {os.path.relpath(repo_root / suite, plugin_root)}")
            for reason in reasons:
                print(f"    <- {reason}")
    if unmapped:
        advice = "run make lint and the checks docs/code-map.md lists for the area"
        print(f"Files with no mapped suite: {len(unmapped)}; {advice}")
        for path in unmapped:
            print(f"  {path}")


def repository_path(value: str, repo_root: Path, plugin_root: Path) -> str:
    """Resolve a path given from the repository, the plugin, or the working directory; "" when none has it."""
    for base in (repo_root, plugin_root, Path.cwd()):
        file = Path(os.path.normpath(base / value))
        if file.is_file() and file.is_relative_to(repo_root):
            return file.relative_to(repo_root).as_posix()
    return ""


def print_suites_for(values: Sequence[str], inventory: SuiteInventory, repo_root: Path, plugin_root: Path) -> int:
    """Print the suites that cover the named files, without running them; 1 when a file has none."""
    paths = {value: repository_path(value, repo_root, plugin_root) for value in values}
    missing = [value for value, path in paths.items() if not path]
    if missing:
        print(f"suites-for: not a file in this repository: {', '.join(missing)}", file=sys.stderr)
        return 1
    suites, unmapped = select_suites(list(dict.fromkeys(paths.values())), inventory, repo_root, plugin_root.name)
    print_suites(suites, unmapped, repo_root, plugin_root)
    return 1 if unmapped else 0


def main(
    argv: Sequence[str],
    repo_root: Path = REPO_ROOT,
    plugin_root: Path = PLUGIN_ROOT,
    run: Run = subprocess.run,
) -> int:
    parser = argparse.ArgumentParser(description="Run suites for changed files or list paths for formatting.")
    parser.add_argument("--base", default="origin/main", help="ref whose merge base the change is compared with")
    parser.add_argument("--list-changed", action="store_true", help="emit NUL-delimited paths for formatting")
    parser.add_argument("--suites-for", nargs="+", metavar="PATH", help="print the suites that cover these files")
    parser.add_argument("pathspecs", nargs="*", help="Git pathspecs for --list-changed")
    args = parser.parse_args(argv)
    if args.pathspecs and not args.list_changed:
        parser.error("pathspecs require --list-changed")

    inventory_path = plugin_root / INVENTORY
    if args.suites_for:
        return print_suites_for(
            args.suites_for, json.loads(inventory_path.read_text(encoding="utf-8")), repo_root, plugin_root
        )

    paths, has_base = changed_files(
        args.base, repo_root, format_pathspecs=args.pathspecs if args.list_changed else None
    )
    if args.list_changed:
        sys.stdout.buffer.write(b"".join(os.fsencode(path) + b"\0" for path in paths))
        return 0

    inventory: SuiteInventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    suites, unmapped = select_suites(paths, inventory, repo_root, plugin_root.name)

    if not has_base:
        print(f"test-changed: {args.base} not found; only uncommitted and untracked files count.", file=sys.stderr)
    if not paths:
        print(f"No files changed against {args.base}; no tests ran.")
        return 0

    print(f"Changed files against {args.base}: {len(paths)}")
    print_suites(suites, unmapped, repo_root, plugin_root)
    if not suites:
        print("No tests ran.")
        return 0

    failed: list[str] = []
    for runner, command in runner_commands(list(suites), repo_root, plugin_root):
        print(f"\n$ {' '.join(command)}", flush=True)
        if run(command, cwd=plugin_root).returncode and runner not in failed:
            failed.append(runner)
    if failed:
        print(f"\ntest-changed: {', '.join(failed)} suites failed.", file=sys.stderr)
        return 1
    print(f"\ntest-changed: all {len(suites)} selected suites passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
