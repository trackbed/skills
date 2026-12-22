#!/usr/bin/env python3
"""List every agent-facing text file in a repository with its size and how agents reach it.

Usage:
  text-inventory.py [--root DIR] [--exclude GLOB ...] [--format markdown|json]

Reads tracked and untracked files, including ignored project-local Claude instructions.
A file is agent-facing when it is an
instruction file a host loads (AGENTS.md, CLAUDE.md, Cursor and Copilot rules), a skill,
command, or subagent definition, or a Markdown document about architecture, specs,
decisions, or contribution. `reach` says how an agent meets it:

  auto       loaded into every session in this directory (root instruction files and their imports)
  scoped     loaded when the agent works under that directory (nested instruction files, path rules)
  listed     only a name and description are listed until invoked (skills, commands, subagents)
  on-demand  read only when something points the agent at it (docs)

Bytes are exact. Tokens are an estimate of bytes / 4.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path
from typing import TypedDict

from ablation_plan import CLAUDE_ROOT_FILES, PlanError, frontmatter_value, instruction_imports, worktree_files

ROOT_INSTRUCTIONS = CLAUDE_ROOT_FILES | {
    "GEMINI.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".github/copilot-instructions.md",
}
RULE_DIRS = (
    ".cursor/rules/",
    ".claude/rules/",
    ".github/instructions/",
    ".clinerules/",
    ".windsurf/rules/",
    ".kiro/steering/",
)
DEFINITION_DIRS = {
    ".claude/commands/": "command",
    ".claude/agents/": "subagent",
    ".codex/prompts/": "command",
    ".github/prompts/": "command",
    ".github/chatmodes/": "subagent",
}
DOC_HINTS = re.compile(
    r"(^|/)(docs?|adr|adrs|decisions|rfcs?|specs?|design|architecture)(/|$)"
    r"|(^|/)(ARCHITECTURE|CONTRIBUTING|DEVELOPMENT|STYLEGUIDE|CONVENTIONS|SPEC|DESIGN)[^/]*\.md$",
    re.IGNORECASE,
)
TEXT_SUFFIXES = (".md", ".mdx", ".mdc", ".txt")


class Exposure(TypedDict):
    """What kind of agent-facing text a file is, and how an agent meets it (see `reach` above)."""

    surface: str
    reach: str


class InventoryRow(Exposure):
    """`skill` is the directory of the skill the file belongs to, or empty."""

    path: str
    skill: str
    bytes: int
    lines: int
    tokens_est: int


def listed_files(root: Path) -> list[str]:
    root = root.resolve()
    return sorted(p for p in worktree_files(root) if root in (root / p).resolve().parents and (root / p).is_file())


def skill_dir(path: str, skill_dirs: set[str]) -> str | None:
    """The directory of the skill a file belongs to, when some ancestor holds a SKILL.md."""
    parts = path.split("/")
    for index in range(len(parts) - 1, 0, -1):
        if "/".join(parts[:index]) in skill_dirs:
            return "/".join(parts[:index])
    return None


def classify(path: str, skill_dirs: set[str]) -> Exposure | None:
    """Surface and reach for an agent-facing text file; None for code, assets, and other files."""
    name = path.rsplit("/", 1)[-1]
    if path in ROOT_INSTRUCTIONS:
        return {"surface": "root-instructions", "reach": "auto"}
    if name in ROOT_INSTRUCTIONS and "/" in path and not path.startswith(".github/"):
        return {"surface": "nested-instructions", "reach": "scoped"}
    if not name.lower().endswith(TEXT_SUFFIXES):
        return None
    if any(path.startswith(prefix) for prefix in RULE_DIRS):
        return {"surface": "rules", "reach": "scoped"}
    if skill_dir(path, skill_dirs):
        return {"surface": "skill", "reach": "listed"}
    for prefix, kind in DEFINITION_DIRS.items():
        if path.startswith(prefix):
            return {"surface": kind, "reach": "listed"}
    if DOC_HINTS.search(path):
        return {"surface": "doc", "reach": "on-demand"}
    return None


def inventory(root: Path, excludes: list[str]) -> list[InventoryRow]:
    """One row per agent-facing file, most widely loaded first and largest first within a surface."""
    files = [p for p in listed_files(root) if not any(fnmatch.fnmatch(p, g) for g in excludes)]
    skill_dirs = {p.rsplit("/", 1)[0] for p in files if p.endswith("/SKILL.md")}
    imported = instruction_imports(root, set(files), {path for path in ROOT_INSTRUCTIONS if path.endswith(".md")})
    rows: list[InventoryRow] = []
    for path in files:
        info = classify(path, skill_dirs)
        if (
            path.startswith(".claude/rules/")
            and path.endswith(".md")
            and frontmatter_value(root / path, "paths") is None
        ):
            info = {"surface": "rules", "reach": "auto"}
        if path in imported:
            info = {"surface": info["surface"] if info else "import", "reach": "auto"}
        if info is None:
            continue
        data = (root / path).read_bytes()
        rows.append(
            {
                "path": path,
                **info,
                "skill": skill_dir(path, skill_dirs) or "",
                "bytes": len(data),
                "lines": data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0),
                "tokens_est": len(data) // 4,
            }
        )
    order = {"auto": 0, "scoped": 1, "listed": 2, "on-demand": 3}
    rows.sort(key=lambda r: (order[r["reach"]], r["surface"], -r["bytes"]))
    return rows


def markdown(rows: list[InventoryRow]) -> str:
    lines = ["| Path | Surface | Reach | Bytes | Lines | ~Tokens |", "| --- | --- | --- | ---: | ---: | ---: |"]
    lines += [
        f"| `{r['path']}` | {r['surface']} | {r['reach']} | {r['bytes']} | {r['lines']} | {r['tokens_est']} |"
        for r in rows
    ]
    totals: dict[str, list[int]] = {}
    for r in rows:
        bucket = totals.setdefault(r["reach"], [0, 0])
        bucket[0] += 1
        bucket[1] += r["bytes"]
    lines += ["", "| Reach | Files | Bytes |", "| --- | ---: | ---: |"]
    lines += [f"| {reach} | {count} | {size} |" for reach, (count, size) in totals.items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--exclude", action="append", default=[], help="glob of paths to leave out; repeatable")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args(argv)
    try:
        rows = inventory(args.root.resolve(), args.exclude)
    except PlanError as error:
        print(f"inventory: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(json.dumps(rows, indent=2) + "\n" if args.format == "json" else markdown(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
