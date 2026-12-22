#!/usr/bin/env python3
"""Derive the test suites that cover each skill from the files the suites read.

  python3 skill_suites.py PATH...

Prints the Bats and Python suites that cover the skills containing each PATH,
one repository-relative suite per line.

A suite covers a skill when it names a file inside the skill's directory, as a
literal skills/<name>/ path or as a Python quoted path join such as
root / "skills" / "<name>". The `skill_contract_exceptions` list in
config/coverage-production-sources.json corrects that scan: an `incidental`
entry drops a path the suite names without covering the skill, and an
`indirect` entry adds coverage the scan cannot see, such as a path the suite
builds at run time. The skill contract linter checks the exceptions.

suites_naming applies the same idea to any other file: a suite that spells out
a file's path is taken to cover it. tests_of_skill_code finds the unit tests that
run a skill's scripts or assets. scripts/changed-tests.py uses all three lookups.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypedDict

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
INVENTORY = Path("config") / "coverage-production-sources.json"
EXCEPTION_KINDS = ("incidental", "indirect")

# Accept both shell paths and Python's root / "skills" / "domain:name" spelling.
PATH_JOIN = re.compile(r"""["']\s*/\s*["']""")
SKILL_REFERENCE = re.compile(r"""\bskills/([a-z][a-z0-9-]*(?::[a-z0-9-]+)*)(?=[/"'\s])""")
SKILL_CODE_REFERENCE = re.compile(r"""\bskills/([a-z][a-z0-9-]*(?::[a-z0-9-]+)*)/(?:scripts|assets)(?=[/"'\s])""")
# The Node spelling separates the parts with commas: path.join(root, "shared", "git").
ANY_PATH_JOIN = re.compile(r"""["']\s*[/,]\s*["']""")
PATH_TOKEN = re.compile(r"[\w.:@-]+(?:/[\w.:@-]+)+")


class LanguageSources(TypedDict):
    """One language section of config/coverage-production-sources.json; every other source there is measured."""

    contract_only: dict[str, list[str]]


class JavaScriptSources(LanguageSources, total=False):
    excluded: dict[str, str]


class SuiteInventory(TypedDict, total=False):
    """The parts of config/coverage-production-sources.json that map files to suites.

    `skill_contract_exceptions` stays undecoded because parse_exceptions reports malformed entries.
    """

    javascript: JavaScriptSources
    python: LanguageSources
    shell: LanguageSources
    measured_suites: dict[str, list[str]]
    path_suites: dict[str, list[str]]
    skill_contract_exceptions: object


@dataclass(frozen=True)
class CoverageException:
    suite: str
    skills: tuple[str, ...]
    kind: str


def referenced_skills(text: str, discovered: set[str]) -> set[str]:
    """Return the discovered SKILL.md paths whose directory the text names."""
    names = set(SKILL_REFERENCE.findall(PATH_JOIN.sub("/", text)))
    return {skill for skill in discovered if PurePosixPath(skill).parent.name in names}


def scan_suites(root: Path, discovered: set[str], plugin: str) -> dict[str, set[str]]:
    """Map each Bats and Python suite to the discovered skills it names."""
    tests = root / plugin / "tests"
    suites = set(tests.glob("**/*.bats")) | set(tests.glob("python/test_*.py"))
    return {
        path.relative_to(root).as_posix(): referenced_skills(path.read_text(encoding="utf-8"), discovered)
        for path in sorted(suites)
    }


def test_suites(root: Path, plugin: str) -> list[Path]:
    """Return every Bats, Python, and Node suite the plugin's runners start."""
    tests = root / plugin / "tests"
    return sorted([*tests.glob("*.bats"), *tests.glob("python/test_*.py"), *tests.glob("node/*.test.js")])


def suites_naming(root: Path, plugin: str, paths: Sequence[str]) -> dict[str, list[str]]:
    """Map each repository-relative path to the sorted suites whose text spells it out.

    A suite may write the path from the repository or from the plugin directory, after any prefix such as
    `$PLUGIN_ROOT/`. A file at the repository root counts only as `../README.md`, because its bare name is too
    ambiguous to match.
    """
    spellings: dict[str, str] = {}
    for path in paths:
        for spelling in (path if "/" in path else f"../{path}", path.removeprefix(f"{plugin}/")):
            if "/" in spelling:
                spellings[spelling] = path
    if not spellings:
        return {}
    naming: dict[str, list[str]] = {}
    for suite in test_suites(root, plugin):
        text = ANY_PATH_JOIN.sub("/", suite.read_text(encoding="utf-8"))
        named: set[str] = set()
        for token in set(PATH_TOKEN.findall(text)):
            parts = token.rstrip(".").split("/")
            for start in range(len(parts) - 1):
                path_named = spellings.get("/".join(parts[start:]))
                if path_named is not None:
                    named.add(path_named)
        for path in named:
            naming.setdefault(path, []).append(suite.relative_to(root).as_posix())
    return naming


def parse_exceptions(inventory: Mapping[str, object]) -> tuple[list[CoverageException], list[str]]:
    """Return the well-formed exceptions and a problem for each malformed one."""
    entries = inventory.get("skill_contract_exceptions", [])
    if not isinstance(entries, list):
        return [], ["skill_contract_exceptions must be an array"]
    exceptions: list[CoverageException] = []
    problems: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            problems.append("skill contract exception must be an object")
            continue
        suite, skills, kind, reason = (entry.get(field) for field in ("suite", "skills", "kind", "reason"))
        if not (
            isinstance(suite, str)
            and suite.strip()
            and isinstance(skills, list)
            and skills
            and all(isinstance(skill, str) and skill.strip() for skill in skills)
            and isinstance(reason, str)
            and reason.strip()
        ):
            problems.append("skill contract exception requires suite, skills, and a non-empty reason")
            continue
        if kind not in EXCEPTION_KINDS:
            problems.append("skill contract exception kind must be incidental or indirect")
            continue
        exceptions.append(CoverageException(suite, tuple(skills), kind))
    return exceptions, problems


def apply_exceptions(scan: dict[str, set[str]], exceptions: Sequence[CoverageException]) -> dict[str, set[str]]:
    """Return the suite-to-skills coverage after dropping incidental and adding indirect references."""
    coverage = {suite: set(skills) for suite, skills in scan.items()}
    for exception in exceptions:
        skills = coverage.setdefault(exception.suite, set())
        if exception.kind == "incidental":
            skills.difference_update(exception.skills)
        else:
            skills.update(exception.skills)
    return coverage


def skill_suites(root: Path, inventory: SuiteInventory, plugin: str, skills: set[str]) -> dict[str, list[str]]:
    """Map requested skill paths to the sorted suites that cover them."""
    if not skills:
        return {}
    exceptions, _problems = parse_exceptions(inventory)
    coverage = apply_exceptions(scan_suites(root, skills, plugin), exceptions)
    by_skill: dict[str, list[str]] = {}
    for suite, covered_skills in sorted(coverage.items()):
        for skill in skills & covered_skills:
            by_skill.setdefault(skill, []).append(suite)
    return by_skill


def tests_of_skill_code(root: Path, inventory: SuiteInventory, plugin: str) -> dict[str, set[str]]:
    """Map each SKILL.md path to the Python and Node test files that name the skill's scripts/ or assets/ folder.

    Those files run the skill's code; one that names only its SKILL.md may use it as sample data. A result can be
    a helper module instead of a suite. Incidental exceptions apply here too.
    """
    tests = root / plugin / "tests"
    exceptions, _problems = parse_exceptions(inventory)
    incidental = {(item.suite, skill) for item in exceptions if item.kind == "incidental" for skill in item.skills}
    by_skill: dict[str, set[str]] = {}
    for test in [*tests.glob("python/*.py"), *tests.glob("node/*.js")]:
        text = ANY_PATH_JOIN.sub("/", test.read_text(encoding="utf-8"))
        path = test.relative_to(root).as_posix()
        for name in set(SKILL_CODE_REFERENCE.findall(text)):
            skill = f"{plugin}/skills/{name}/SKILL.md"
            if (path, skill) not in incidental:
                by_skill.setdefault(skill, set()).add(path)
    return by_skill


def skill_of(path: str, plugin: str) -> str | None:
    """Return the SKILL.md path for a file inside a skill directory."""
    parts = PurePosixPath(path).parts
    if len(parts) >= 4 and parts[0] == plugin and parts[1] == "skills":
        return f"{plugin}/skills/{parts[2]}/SKILL.md"
    return None


def main(argv: Sequence[str], plugin_root: Path = PLUGIN_ROOT) -> int:
    parser = argparse.ArgumentParser(description="Print the test suites that cover the skills containing each path.")
    parser.add_argument(
        "paths", nargs="+", help="a repository-relative file in a skill directory, such as its SKILL.md"
    )
    args = parser.parse_args(argv)

    plugin = plugin_root.name
    skills = {path: skill_of(path, plugin) for path in args.paths}
    unknown = [path for path, skill in skills.items() if skill is None]
    if unknown:
        parser.error(f"not inside {plugin}/skills/<name>/: {', '.join(unknown)}")
    inventory: SuiteInventory = json.loads((plugin_root / INVENTORY).read_text(encoding="utf-8"))
    requested = {skill for skill in skills.values() if skill is not None}
    coverage = skill_suites(plugin_root.parent, inventory, plugin, requested)
    for suite in sorted({suite for suites in coverage.values() for suite in suites}):
        print(suite)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
