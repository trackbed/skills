"""Plan loading, validation, and the pre-registration lock for ablation.py.

The plan is a JSON file inside the eval directory. Every file it names is resolved
relative to that directory. Pre-registration hashes the plan, every file it names,
the resolved commits, and the text under test, so a later command can prove that
nothing the verdict depends on changed after the first run.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import time
from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from atomic_write import atomic_write  # noqa: E402

LOCK_NAME = "prereg.lock.json"
WORKTREE = "WORKTREE"
MIN_REPLICATES = 3
DEFAULT_AGENT_TOOLS = ["Bash", "Edit", "Write", "Read", "Glob", "Grep"]
JUDGE_TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "judge-prompt.md"
TEXT_SUFFIXES = {".md", ".mdx", ".mdc", ".txt"}
CLAUDE_ROOT_FILES = {"CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md", "CLAUDE.local.md"}
CLAUDE_LOCAL_FILE = "CLAUDE.local.md"
RUBRIC_ENTRY = re.compile(r"^- ([\w-]+) \((\d+(?:\.\d+)?) points?\):", re.MULTILINE)
INSTRUCTION_IMPORT = re.compile(r"(?:^|\s)@([\w./-]+\.md)\b")


class PlanError(Exception):
    """A plan, lock, or eval directory problem the user must fix before continuing."""


def fail(message: str) -> None:
    raise PlanError(message)


def read_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise PlanError(f"missing file: {path}") from None
    except json.JSONDecodeError as error:
        raise PlanError(f"{path} is not valid JSON: {error}") from None


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(data, indent=2, sort_keys=True) + "\n", mode="umask", replace_symlink=True)


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def git_bytes(repo: Path, args: Sequence[str], check: bool = True, *, env: dict[str, str] | None = None) -> bytes:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False, env=env)
    if check and result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise PlanError(f"git {' '.join(args)} failed in {repo}: {detail}")
    return result.stdout


def git(repo: Path, args: Sequence[str], check: bool = True, *, env: dict[str, str] | None = None) -> str:
    return git_bytes(repo, args, check, env=env).decode("utf-8", "replace")


def worktree_files(repo: Path) -> set[str]:
    """Include checked-in files and repository-local instructions Claude loads even when ignored."""
    listed = git(repo, ["ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    local = git(
        repo,
        ["ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", f":(glob)**/{CLAUDE_LOCAL_FILE}"],
    )
    return set(filter(None, (listed + local).split("\0")))


def frontmatter_value(source: Path, key: str) -> str | None:
    """Read the value on a top-level frontmatter key, including an empty value before a block list."""
    with source.open(encoding="utf-8-sig", errors="replace") as handle:
        if handle.readline().strip() != "---":
            return None
        prefix = key + ":"
        value = None
        for line in handle:
            if line.rstrip() in ("---", "..."):
                return value
            if line.startswith(prefix):
                value = line[len(prefix) :].strip()
    return None


def read_object(path: Path) -> dict[str, Any]:
    data = read_json(path)
    if not isinstance(data, dict):
        raise PlanError(f"{path} must hold a JSON object")
    return data


def repo_root(start: Path) -> Path:
    return Path(git(start, ["rev-parse", "--show-toplevel"]).strip()).resolve()


def matches_text(path: str, entry: str) -> bool:
    """True when a repository-relative path falls under one text-under-test entry."""
    if entry.endswith("/"):
        return path.startswith(entry) and Path(path).suffix.lower() in TEXT_SUFFIXES
    return path == entry


def text_tier(path: str, text_under_test: dict[str, str]) -> str | None:
    if path in text_under_test:
        return text_under_test[path]
    for entry, tier in text_under_test.items():
        if matches_text(path, entry):
            return tier
    return None


def require_claude_text(path: Path) -> None:
    if path == Path(".cursorrules") or path.parts[:2] == (".cursor", "rules"):
        fail(f"keep Cursor rules outside text_under_test in a Claude Code eval: {path}")


def repository_path(relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        fail(f"path must be relative to its repository: {relative}")
    return path


def contained_path(root: Path, relative: str) -> Path:
    target = root / repository_path(relative)
    if root.resolve() not in target.resolve().parents:
        fail(f"path escapes {root}: {relative}")
    return target


def instruction_imports(root: Path, files: set[str], roots: set[str]) -> set[str]:
    pending = list(roots & files)
    imported: set[str] = set()
    while pending:
        current = pending.pop()
        source = root / current
        if root.resolve() not in source.resolve().parents or not source.is_file():
            continue
        for target in INSTRUCTION_IMPORT.findall(source.read_text(encoding="utf-8", errors="replace")):
            relative = posixpath.normpath((Path(current).parent / target).as_posix())
            if relative in files and relative not in imported:
                imported.add(relative)
                pending.append(relative)
    return imported


def money(value: Any) -> Decimal | None:
    if not isinstance(value, (int, float, str)) or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


class Plan:
    def __init__(self, eval_dir: Path, data: dict[str, Any]):
        self.eval_dir = eval_dir
        self.data = data

    @property
    def text_under_test(self) -> dict[str, str]:
        return cast(dict[str, str], self.data["text_under_test"])

    @property
    def conditions(self) -> dict[str, dict[str, Any]]:
        return cast(dict[str, dict[str, Any]], self.data["conditions"])

    @property
    def tasks(self) -> list[dict[str, Any]]:
        return cast(list[dict[str, Any]], self.data["tasks"])

    @property
    def replicates(self) -> int:
        return int(self.data["replicates"])

    def task(self, task_id: str) -> dict[str, Any]:
        for task in self.tasks:
            if task["id"] == task_id:
                return task
        raise PlanError(f"unknown task: {task_id}")

    def path(self, relative: str) -> Path:
        resolved = (self.eval_dir / relative).resolve()
        if self.eval_dir.resolve() not in resolved.parents and resolved != self.eval_dir.resolve():
            fail(f"plan path escapes the eval directory: {relative}")
        return resolved

    def rubric_criteria(self) -> dict[str, Decimal]:
        entries = RUBRIC_ENTRY.findall(self.path(self.data["rubric"]).read_text(encoding="utf-8"))
        criteria = {name: Decimal(points) for name, points in entries}
        require(bool(criteria) and len(criteria) == len(entries), "rubric must list unique criterion IDs and points")
        require(all(criteria.values()), "rubric criterion points must be positive")
        require(sum(criteria.values()) == money(self.data["rubric_points"]), "rubric points must sum to rubric_points")
        return criteria

    def named_files(self) -> list[str]:
        names = [self.data["rubric"]]
        for task in self.tasks:
            names.append(task["prompt"])
            if task.get("enforcement_patch"):
                names.append(task["enforcement_patch"])
            for probe in task["probes"]:
                names.extend(probe.get("files", {}).values())
        for condition in self.conditions.values():
            names.extend(condition.get("replace", {}).values())
        return sorted(set(names))


def load_plan(eval_dir: Path) -> Plan:
    plan = Plan(eval_dir.resolve(), read_object(eval_dir / "plan.json"))
    validate(plan)
    return plan


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def validate(plan: Plan) -> None:
    data = plan.data
    for key in (
        "text_under_test",
        "conditions",
        "tasks",
        "rubric",
        "rubric_points",
        "replicates",
        "budget_usd",
        "agent",
        "judge",
        "prune_rule",
    ):
        require(key in data, f"plan.json is missing `{key}`")
    tiers = set(plan.text_under_test.values())
    require(bool(plan.text_under_test), "text_under_test is empty")
    for entry in plan.text_under_test:
        require_claude_text(repository_path(entry))
    require(len(plan.conditions) >= 2, "an ablation needs at least two conditions")
    for name, condition in plan.conditions.items():
        require(bool(re.fullmatch(r"[\w-]+", name)), f"condition name must be a path-safe identifier: {name}")
        unknown = set(condition.get("tiers", [])) - tiers
        require(not unknown, f"condition {name} names unknown tiers: {sorted(unknown)}")
        for target in condition.get("replace", {}):
            require(
                not target.endswith("/") and target in plan.text_under_test,
                f"condition {name} replaces {target}, which is not a text-under-test file",
            )
    require(plan.replicates >= MIN_REPLICATES, f"replicates must be at least {MIN_REPLICATES}")
    require(bool(plan.tasks), "plan has no tasks")
    seen = set()
    for task in plan.tasks:
        require(
            bool(re.fullmatch(r"[\w-]+", task.get("id", ""))) and task["id"] not in seen,
            "every task needs a unique path-safe id",
        )
        seen.add(task["id"])
        require(bool(task.get("base")), f"task {task['id']} needs a base commit")
        require(bool(task.get("prompt")), f"task {task['id']} needs a prompt file")
        require(bool(task.get("probes")), f"task {task['id']} needs at least one probe")
        for hidden in task.get("hide", []):
            repository_path(hidden)
        for probe in task["probes"]:
            require(bool(probe.get("name")), f"task {task['id']} has a probe without a name")
            command = probe.get("cmd")
            require(
                isinstance(command, list) and bool(command) and all(isinstance(part, str) and part for part in command),
                f"probe {probe.get('name')}: cmd must be a non-empty list of arguments; wrap shell syntax as "
                '["sh", "-c", "..."]',
            )
            require(float(probe.get("points", 0)) > 0, f"probe {probe.get('name')} needs positive points")
            for target in probe.get("files", {}):
                repository_path(target)
    require(float(data["rubric_points"]) > 0, "rubric_points must be positive")
    agent, judge = data["agent"], data["judge"]
    require(bool(agent.get("model")) and bool(judge.get("model")), "agent.model and judge.model are required")
    require(agent["model"] != judge["model"], "the judge must be a different model from the agent under test")
    require(bool(money(data["budget_usd"])), "budget_usd must be the positive total budget approved for this eval")
    require(bool(money(agent.get("max_budget_usd", 5))), "agent.max_budget_usd must be positive")
    require(bool(money(judge.get("max_budget_usd", 1))), "judge.max_budget_usd must be positive")
    rule = data["prune_rule"]
    require(rule.get("statistic") == "median", "prune_rule.statistic must be `median`")
    require(bool(money(rule.get("min_margin"))), "prune_rule.min_margin must be positive")
    require(rule.get("scope") == "every-task", "prune_rule.scope must be `every-task`")
    comparisons = rule.get("comparisons") or []
    require(bool(comparisons), "prune_rule.comparisons is empty")
    chain: list[str] = []
    for pair in comparisons:
        require(len(pair) == 2 and all(name in plan.conditions for name in pair), f"bad comparison: {pair}")
        if chain:
            require(pair[0] == chain[-1] and pair[1] not in chain, "comparisons must form one ordered pruning chain")
        else:
            chain.append(pair[0])
        chain.append(pair[1])
        larger, smaller = (condition_text_files_spec(plan, name) for name in pair)
        require(larger != smaller, f"comparison {pair} compares identical text sets")
        big, small = (plan.conditions[name] for name in pair)
        small_tiers = set(small.get("tiers", []))
        require(small_tiers.issubset(big.get("tiers", [])), f"comparison {pair} adds a tier to the smaller condition")
        for path in small.get("replace", {}):
            require(
                path in big.get("replace", {}) or plan.text_under_test[path] in big.get("tiers", []),
                f"comparison {pair} adds a replacement without a larger-condition file: {path}",
            )
        for path in big.get("replace", {}).keys() - small.get("replace", {}).keys():
            require(plan.text_under_test[path] not in small_tiers, f"comparison {pair} restores original text: {path}")
    require(set(chain) == plan.conditions.keys(), "comparisons must include every condition in the pruning chain")
    full = plan.conditions[chain[0]]
    require(
        set(full.get("tiers", [])) == tiers and not full.get("replace"), "first condition must use all original text"
    )
    for name in plan.named_files():
        require(plan.path(name).is_file(), f"plan names a missing file: {name}")
    plan.rubric_criteria()


def condition_text_files_spec(plan: Plan, condition: str) -> Any:
    spec = plan.conditions[condition]
    return (tuple(sorted(spec.get("tiers", []))), tuple(sorted(spec.get("replace", {}).items())))


def resolve_commit(repo: Path, ref: str) -> str:
    return git(repo, ["rev-parse", "--verify", f"{ref}^{{commit}}"]).strip()


def overlay_files(repo: Path, overlay: str, text_under_test: dict[str, str]) -> dict[str, bytes]:
    """Text-under-test files and contents, from the working tree or a commit."""
    if overlay == WORKTREE:
        for entry in text_under_test:
            if entry.endswith("/") and (repo / entry).is_symlink():
                fail(f"use the repository-relative target of instruction directory {entry} in text_under_test")
        files = {}
        for path in sorted(worktree_files(repo)):
            if not text_tier(path, text_under_test):
                continue
            source = contained_path(repo, path)
            if source.is_file():
                files[path] = source.read_bytes()
        return files
    listed: dict[str, bytes] = {}
    for tree_entry in filter(None, git_bytes(repo, ["ls-tree", "-r", "-z", overlay]).split(b"\0")):
        metadata, raw_path = tree_entry.split(b"\t", 1)
        listed[os.fsdecode(raw_path)] = metadata.split()[0]
    for entry in text_under_test:
        if entry.endswith("/") and entry.rstrip("/") in listed:
            fail(f"use the repository-relative target of instruction directory {entry} in text_under_test")
    paths = [path for path in listed if text_tier(path, text_under_test)]
    for path in paths:
        if listed[path] == b"120000":
            fail(
                f"historical overlay {overlay} treats {path} as a symlink; register its repository-relative "
                "target instead"
            )
    return {path: git_bytes(repo, ["show", f"{overlay}:{path}"]) for path in sorted(paths)}


def fingerprint(plan: Plan, repo: Path) -> dict[str, Any]:
    resolved: dict[str, dict[str, str]] = {}
    text: dict[str, dict[str, str]] = {}
    for task in plan.tasks:
        overlay = task.get("overlay_from", WORKTREE)
        resolved[task["id"]] = {
            "base": resolve_commit(repo, task["base"]),
            "overlay": overlay if overlay == WORKTREE else resolve_commit(repo, overlay),
        }
        files = overlay_files(repo, resolved[task["id"]]["overlay"], plan.text_under_test)
        require(bool(files), f"task {task['id']}: no text-under-test files found at {overlay}")
        for path in files:
            require_claude_text(Path(path))
        text[task["id"]] = {path: sha256_bytes(content) for path, content in files.items()}
    return {
        "plan": sha256_file(plan.eval_dir / "plan.json"),
        "judge_template": sha256_file(JUDGE_TEMPLATE),
        "files": {name: sha256_file(plan.path(name)) for name in plan.named_files()},
        "resolved": resolved,
        "text": text,
    }


def check_patch_paths(plan: Plan, repo: Path) -> None:
    for task in plan.tasks:
        if not task.get("enforcement_patch"):
            continue
        patch = str(plan.path(task["enforcement_patch"]))
        # Reverse stats include the original name of a rename.
        changed = {
            Path(os.fsdecode(record.split(b"\t", 2)[2]))
            for direction in ([], ["--reverse"])
            for record in git_bytes(repo, ["apply", "--numstat", "-z", *direction, "--", patch]).split(b"\0")
            if record
        }
        for path in sorted(changed):
            if text_tier(path.as_posix(), plan.text_under_test):
                fail(f"task {task['id']}: enforcement patch path {path} overlaps text under test")
        for entry in task.get("hide", []):
            hidden = Path(entry)
            for path in changed:
                if path == hidden or hidden in path.parents or path in hidden.parents:
                    fail(f"task {task['id']}: hidden path {entry} overlaps enforcement patch path {path}")


def write_lock(plan: Plan, repo: Path, replace: bool) -> dict[str, Any]:
    lock_path = plan.eval_dir / LOCK_NAME
    if (plan.eval_dir / "paid-attempts.json").exists() or any((plan.eval_dir / "runs").rglob("transcript.jsonl")):
        fail("runs already exist; pre-registration is frozen. Start a new eval directory to change the plan.")
    if lock_path.exists() and not replace:
        fail(f"{lock_path} exists; pass --replace to re-register before any run")
    check_patch_paths(plan, repo)
    lock = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fingerprint(plan, repo)}
    write_json(lock_path, lock)
    return lock


def verify_lock(plan: Plan, repo: Path) -> dict[str, Any]:
    lock = read_object(plan.eval_dir / LOCK_NAME)
    current = fingerprint(plan, repo)
    changed = [key for key, value in current.items() if lock.get(key) != value]
    if changed:
        fail(
            f"pre-registration changed since {lock.get('created_at')}: {', '.join(changed)}. Results from this "
            "eval directory no longer count."
        )
    check_patch_paths(plan, repo)
    return lock


def eprint(*parts: Iterable[Any]) -> None:
    print(*parts, file=sys.stderr)
