"""Blinded bundles, probe tests, the judge model, and the pre-registered verdict for ablation.py."""

from __future__ import annotations

import fnmatch
import json
import os
import random
import re
import secrets
import shutil
import statistics
import subprocess
import tempfile
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import TypedDict, cast

from ablation_budget import Budget
from ablation_plan import (
    JUDGE_TEMPLATE,
    WORKTREE,
    Plan,
    PlanError,
    PlanLock,
    PlanProbe,
    contained_path,
    eprint,
    fail,
    git,
    git_bytes,
    money,
    overlay_files,
    read_object,
    sha256_bytes,
    text_tier,
    write_json,
)
from ablation_runs import AuditReport, RunIdentity, RunRecord

# isort: split
from json_values import JsonObject, object_value

HEX_RUN = re.compile(r"\b[0-9a-f]{7,64}\b")
CACHE_PATTERNS = [
    ".git/",
    "*__pycache__*",
    "*.pyc",
    "node_modules/*",
    ".pytest_cache/*",
    ".mypy_cache/*",
    ".ruff_cache/*",
]
JSON_BLOCK = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


class ProbeOutcome(TypedDict):
    """`status` is the exit code, or None when the probe timed out or could not start."""

    name: str
    passed: bool
    status: int | None
    points: float
    tail: str


class Judgment(TypedDict):
    """A judge reply whose criteria match the rubric and add up to `total`."""

    total: float
    criteria: list[object]
    notes: str


class JudgeSummary(TypedDict):
    judged: int
    bundles: int
    budget_blocked: int


class GradedCell(TypedDict):
    """Exact scores for one task and condition; `median` is None without any graded run."""

    scores: list[Decimal]
    median: Decimal | None


class ScoreCell(TypedDict):
    """A GradedCell as scorecard.json stores it."""

    scores: list[float]
    median: float | None


class ConditionComparison(TypedDict):
    """`deltas` is the larger condition's median minus the smaller's, per task.

    `decision` is `keep` when every task's delta reaches the margin, `undecided` when a task lacks graded replicates,
    and `drop` otherwise. `apply` marks a drop that the pruning chain reached.
    """

    larger: str
    smaller: str
    deltas: dict[str, float | None]
    min_margin: float
    decision: str
    text: list[str]
    apply: bool
    extra_text_hurt_on: list[str]


class Scorecard(TypedDict):
    """The verdict in scorecard.json; `delete` and `replace` are empty while any `blocked_paths` remain."""

    cells: dict[str, ScoreCell]
    comparisons: list[ConditionComparison]
    incomplete: list[str]
    selected_condition: str
    blocked_paths: list[str]
    delete: list[str]
    replace: dict[str, str]


def valid_run_keys(plan: Plan) -> set[str]:
    report = cast(AuditReport, optional_object(plan.eval_dir / "audit.json"))
    return {run_key(run) for run in report.get("runs", []) if run["valid"]}


def valid_runs(plan: Plan) -> list[RunRecord]:
    """The records of the runs the audit marked valid, in key order."""
    runs = plan.eval_dir / "runs"
    return [cast(RunRecord, read_object(runs / key / "meta.json")) for key in sorted(valid_run_keys(plan))]


def run_key(run: RunIdentity) -> str:
    """The run's directory under runs/, which also keys the sealed key and probes.json."""
    return f"{run['task']}/{run['condition']}/r{run['replicate']}"


def excluded(path: str, patterns: list[str]) -> bool:
    """Match a path against globs, where a pattern ending in `/` covers that directory."""
    for pattern in patterns:
        if pattern.endswith("/") and path.startswith(pattern):
            return True
        if path == pattern or fnmatch.fnmatch(path, pattern):
            return True
    return False


def scrub(text: str, workspace: Path, shas: set[str]) -> str:
    """Redact run paths and commit identifiers while preserving ordinary source tokens."""
    for path in {str(workspace), os.path.realpath(workspace)}:
        text = text.replace(path, "<repo>")
    return HEX_RUN.sub(lambda m: "<sha>" if any(sha.startswith(m.group(0)) for sha in shas) else m.group(0), text)


def bundle_patch(workspace: Path, base: str, omit: Callable[[str], bool]) -> str:
    """The run's diff from `base`, with untracked files and without omitted paths, leaving its index unchanged."""
    with tempfile.TemporaryDirectory(prefix="prune-bundle-index-") as scratch:
        index = Path(scratch) / "index"
        original = workspace / git(workspace, ["rev-parse", "--git-path", "index"]).strip()
        env = {**os.environ, "GIT_INDEX_FILE": str(index)}
        if original.is_file():
            shutil.copyfile(original, index)
        else:
            git(workspace, ["read-tree", "HEAD"], env=env)
        git(workspace, ["add", "-A"], env=env)
        changed = git(workspace, ["diff", "--cached", "--name-only", "--no-renames", "-z", base], env=env)
        paths = [path for path in changed.split("\0") if path and not omit(path)]
        if not paths:
            return ""
        return git(
            workspace,
            [
                "--literal-pathspecs",
                "diff",
                "--cached",
                "--no-color",
                "--src-prefix=a/",
                "--dst-prefix=b/",
                base,
                "--",
                *paths,
            ],
            env=env,
        )


def make_bundle(plan: Plan, meta: RunRecord, bundle_dir: Path) -> None:
    """Write the prompt, diff, and artifacts a judge sees, without text under test, run paths, or commit IDs."""
    task = plan.task(meta["task"])
    workspace = Path(meta["workspace"])
    patterns = [*CACHE_PATTERNS, *task.get("bundle_exclude", [])]

    def omit(path: str) -> bool:
        return bool(text_tier(path, plan.text_under_test)) or excluded(path, patterns)

    patch = bundle_patch(workspace, meta["snapshot_commit"], omit)
    bundle_dir.mkdir(parents=True)
    shas = set(git(workspace, ["rev-list", "--all", meta["snapshot_commit"]]).split())
    (bundle_dir / "diff.patch").write_text(scrub(patch, workspace, shas), encoding="utf-8")
    (bundle_dir / "task.md").write_text(plan.path(task["prompt"]).read_text(encoding="utf-8"), encoding="utf-8")
    for pattern in task.get("artifacts", []):
        for source in sorted(workspace.glob(pattern)):
            relative = source.relative_to(workspace).as_posix()
            if omit(relative):
                continue
            safe_source = contained_path(workspace, relative).resolve()
            if not safe_source.is_file() or omit(safe_source.relative_to(workspace.resolve()).as_posix()):
                continue
            try:
                body = safe_source.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                raise PlanError(f"judge artifact must be UTF-8 text: {relative}") from None
            if "\0" in body:
                fail(f"judge artifact must be UTF-8 text: {relative}")
            target = bundle_dir / "artifacts" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(scrub(body, workspace, shas), encoding="utf-8")


def blind(plan: Plan, sandbox: Path) -> dict[str, str]:
    """Write one bundle per valid run under random IDs; the key stays in sealed/."""
    key_path = plan.eval_dir / "sealed" / "key.json"
    key = cast("dict[str, str]", optional_object(key_path))
    bundle_ids = {run: bundle_id for bundle_id, run in key.items()}
    for meta in valid_runs(plan):
        run = run_key(meta)
        bundle_id = bundle_ids.get(run) or secrets.token_hex(4)
        bundle_dir = sandbox / "blind" / bundle_id
        if bundle_id in key and bundle_dir.is_dir():
            continue
        bundle_dir.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".bundle-", dir=bundle_dir.parent) as scratch:
            prepared = Path(scratch) / bundle_id
            make_bundle(plan, meta, prepared)
            prepared.rename(bundle_dir)
        key[bundle_id] = run
    write_json(key_path, key)
    return key


def run_probes(plan: Plan, repo: Path, lock: PlanLock) -> dict[str, list[ProbeOutcome]]:
    """Run each valid run's probes once, each in its own copy of the workspace with the hidden paths restored.

    probes.json is saved after every run, so an interrupted command resumes with the runs it has not probed.
    """
    results_path = plan.eval_dir / "probes.json"
    results = cast("dict[str, list[ProbeOutcome]]", optional_object(results_path))
    for meta in valid_runs(plan):
        if run_key(meta) in results:
            continue
        task = plan.task(meta["task"])
        base = lock["resolved"][task["id"]]["base"]
        outcomes = []
        for probe in task["probes"]:
            with tempfile.TemporaryDirectory(prefix="prune-probe-") as scratch:
                tree = Path(scratch) / "repo"
                shutil.copytree(meta["workspace"], tree, symlinks=True)
                for hidden in task.get("hide", []):
                    restore(repo, base, hidden, tree)
                outcomes.append(probe_outcome(plan, probe, tree))
        results[run_key(meta)] = outcomes
        write_json(results_path, results)
        eprint(f"{run_key(meta)}: {sum(o['points'] for o in outcomes)} probe points")
    return results


def restore(repo: Path, commit: str, path: str, tree: Path) -> None:
    """Write a hidden file or directory back from its commit; reject a symlink that would leave the probe tree."""
    listed = git_bytes(repo, ["--literal-pathspecs", "ls-tree", "-r", "-z", commit, "--", path]).split(b"\0")
    listed = [p for p in listed if p]
    if not listed:
        fail(f"hidden path {path} does not exist at {commit}")
    for entry in listed:
        metadata, item = entry.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        if kind != "blob":
            fail(f"hidden path is not a tracked file: {os.fsdecode(item)}")
        target = contained_path(tree, os.fsdecode(item))
        target.parent.mkdir(parents=True, exist_ok=True)
        data = git_bytes(repo, ["cat-file", "blob", oid])
        if target.is_symlink() or mode == "120000" and target.is_file():
            target.unlink()
        if mode == "120000":
            link = os.fsdecode(data)
            if Path(link).is_absolute() or tree.resolve() not in (target.parent / link).resolve().parents:
                fail(f"hidden symlink would escape the probe tree: {os.fsdecode(item)}")
            target.symlink_to(link)
        else:
            target.write_bytes(data)
            target.chmod(0o755 if mode == "100755" else 0o644)


def probe_outcome(plan: Plan, probe: PlanProbe, tree: Path) -> ProbeOutcome:
    """Add the probe's held-out files and run it; a timeout or launch failure scores zero points."""
    for target, source in probe.get("files", {}).items():
        destination = contained_path(tree, target)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink():
            destination.unlink()
        shutil.copy(plan.path(source), destination)
    try:
        completed = subprocess.run(
            [str(part) for part in probe["cmd"]],
            cwd=tree,
            capture_output=True,
            timeout=int(probe.get("timeout", 900)),
            check=False,
        )
        passed, status = completed.returncode == 0, completed.returncode
        tail = (completed.stdout + completed.stderr).decode("utf-8", "replace")[-2000:]
    except subprocess.TimeoutExpired:
        passed, status, tail = False, None, "timed out"
    except OSError as error:
        passed, status, tail = False, None, str(error)
    return {
        "name": probe["name"],
        "passed": passed,
        "status": status,
        "points": float(probe["points"]) if passed else 0.0,
        "tail": tail,
    }


def judge_command(plan: Plan) -> list[str]:
    """The headless judge call, limited to reading files in the bundle it starts in."""
    judge = plan.data["judge"]
    return [
        judge.get("cmd", plan.data["agent"].get("cmd", "claude")),
        "-p",
        "--output-format",
        "json",
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--model",
        judge["model"],
        "--max-budget-usd",
        str(judge.get("max_budget_usd", 1)),
        "--tools",
        "Read,Glob,Grep",
    ]


def judge_prompt(plan: Plan) -> str:
    template = JUDGE_TEMPLATE.read_text(encoding="utf-8")
    rubric = plan.path(plan.data["rubric"]).read_text(encoding="utf-8")
    return template.replace("{{RUBRIC}}", rubric).replace("{{MAX_POINTS}}", str(plan.data["rubric_points"]))


def parse_judgment(text: str, limits: dict[str, Decimal]) -> Judgment:
    """Read the last JSON block of a judge reply.

    Raise ValueError unless it scores every rubric criterion exactly once within its limit and states the right total.
    """
    blocks = JSON_BLOCK.findall(text)
    if not blocks:
        raise ValueError("no ```json block in the judge reply")
    data = object_value(json.loads(blocks[-1]), "judgment")
    criteria = data.get("criteria")
    if not isinstance(criteria, list):
        raise ValueError("criteria must be a list")
    scores: dict[str, Decimal] = {}
    for criterion in criteria:
        if not isinstance(criterion, dict) or not isinstance(criterion.get("id"), str):
            raise ValueError("criterion is missing a string id")
        name = criterion["id"]
        points = money(criterion.get("points"))
        if name not in limits or name in scores or points is None or points > limits[name]:
            raise ValueError(f"invalid or duplicate score for criterion {name}")
        scores[name] = points
    total = sum(scores.values(), Decimal(0))
    if scores.keys() != limits.keys() or money(data.get("total")) != total:
        raise ValueError("total must equal the scores for every rubric criterion")
    return {"total": float(total), "criteria": criteria, "notes": str(data.get("notes", ""))[:2000]}


def judge(plan: Plan, sandbox: Path, budget: Budget) -> JudgeSummary:
    """Judge each unjudged bundle of a valid run, in random order.

    An unusable reply is reported and left for the next `judge` run. A bundle the budget cannot cover is counted in
    `budget_blocked`. If recording a returned cost fails, stop with the reservation still in place.
    """
    key = cast("dict[str, str]", read_object(plan.eval_dir / "sealed" / "key.json"))
    valid = valid_run_keys(plan)
    bundles = [bundle for bundle, run in key.items() if run in valid]
    out_dir = plan.eval_dir / "judgments"
    pending = [b for b in bundles if not (out_dir / f"{b}.json").exists()]
    if any(not (sandbox / "blind" / bundle_id).is_dir() for bundle_id in pending):
        fail("judge bundles are missing from the current sandbox; run `blind` again")
    random.SystemRandom().shuffle(pending)
    prompt = judge_prompt(plan)
    limits = plan.rubric_criteria()
    budget_blocked = 0
    for bundle_id in pending:
        attempt = budget.reserve(f"judge/{bundle_id}", plan.data["judge"].get("max_budget_usd", 1))
        if attempt is None:
            budget_blocked += 1
            continue
        try:
            completed = subprocess.run(
                judge_command(plan),
                input=prompt.encode("utf-8"),
                cwd=sandbox / "blind" / bundle_id,
                capture_output=True,
                timeout=int(plan.data["judge"].get("timeout_s", 900)),
                check=False,
            )
        except OSError as error:
            budget.release(attempt)
            fail(f"could not start judge for bundle {bundle_id}: {error}")
        except subprocess.TimeoutExpired as error:
            eprint(f"bundle {bundle_id}: judge reply unusable ({error}); rerun `judge` to retry")
            continue
        try:
            reply = json.loads(completed.stdout.decode("utf-8", "replace") or "{}")
            if not isinstance(reply, dict):
                raise ValueError("reply must be a JSON object")
            budget.record(attempt, reply.get("total_cost_usd"))
            if completed.returncode != 0 or reply.get("is_error"):
                raise ValueError(f"judge failed (exit {completed.returncode})")
            judgment = parse_judgment(str(reply.get("result", "")), limits)
        except ValueError as error:
            eprint(f"bundle {bundle_id}: judge reply unusable ({error}); rerun `judge` to retry")
            continue
        except OSError as error:
            fail(f"could not record judge cost for bundle {bundle_id}: {error}")
        write_json(out_dir / f"{bundle_id}.json", {**judgment, "cost_usd": reply.get("total_cost_usd")})
    return {
        "judged": sum((out_dir / f"{b}.json").exists() for b in bundles),
        "bundles": len(bundles),
        "budget_blocked": budget_blocked,
    }


def optional_object(path: Path) -> JsonObject:
    """Read a JSON object, or an empty one when the file does not exist yet."""
    return read_object(path) if path.exists() else {}


def scores(plan: Plan) -> dict[tuple[str, str], list[Decimal]]:
    """Judge total plus probe points per (task, condition), for valid runs that have both."""
    key = cast("dict[str, str]", optional_object(plan.eval_dir / "sealed" / "key.json"))
    probes = cast("dict[str, list[ProbeOutcome]]", optional_object(plan.eval_dir / "probes.json"))
    valid = valid_run_keys(plan)
    table: dict[tuple[str, str], list[Decimal]] = {}
    for bundle_id, run in key.items():
        judgment_path = plan.eval_dir / "judgments" / f"{bundle_id}.json"
        if run not in valid or not judgment_path.exists() or run not in probes:
            continue
        task, condition, _ = run.split("/")
        judgment = Decimal(str(read_object(judgment_path)["total"]))
        value = judgment + sum(Decimal(str(outcome["points"])) for outcome in probes[run])
        table.setdefault((task, condition), []).append(value)
    return table


def condition_changes(plan: Plan, lock: PlanLock, larger: str, smaller: str) -> tuple[list[str], dict[str, str]]:
    """The files that moving from the larger to the smaller condition deletes, and the ones it replaces."""
    big, small = plan.conditions[larger], plan.conditions[smaller]
    removed_tiers = set(big.get("tiers", [])) - set(small.get("tiers", []))
    replacements = {
        path: source for path, source in small.get("replace", {}).items() if big.get("replace", {}).get(path) != source
    }
    removed = {
        path
        for files in lock["text"].values()
        for path in files
        if text_tier(path, plan.text_under_test) in removed_tiers
    }
    removed.update(big.get("replace", {}).keys() - small.get("replace", {}).keys())
    return sorted(removed - small.get("replace", {}).keys()), replacements


def blocked_edits(repo: Path, lock: PlanLock, paths: set[str]) -> list[str]:
    """Paths whose working-tree text differs from the text any task tested, so the verdict does not cover them."""
    if not paths:
        return []
    current = {
        path: sha256_bytes(content)
        for path, content in overlay_files(repo, WORKTREE, dict.fromkeys(paths, "edit")).items()
    }
    return sorted(
        path for path in paths if any(current.get(path) != files.get(path) for files in lock["text"].values())
    )


def verdict(plan: Plan, repo: Path, lock: PlanLock) -> Scorecard:
    """Apply the pre-registered prune rule and write scorecard.json.

    The chain is walked from the full condition: a step is taken only when it is decided and dropped, and the first
    step that is kept or undecided stops the chain. Edits are withheld when the working tree no longer matches the
    tested text.
    """
    table = scores(plan)
    rule = plan.data["prune_rule"]
    margin = Decimal(str(rule["min_margin"]))
    cells: dict[str, GradedCell] = {}
    incomplete = []
    for task in plan.tasks:
        for condition in plan.conditions:
            values = sorted(table.get((task["id"], condition), []))
            cells[f"{task['id']}/{condition}"] = {
                "scores": values,
                "median": statistics.median(values) if values else None,
            }
            if len(values) < plan.replicates:
                incomplete.append(f"{task['id']}/{condition}: {len(values)} of {plan.replicates} graded replicates")
    comparisons: list[ConditionComparison] = []
    full = selected = rule["comparisons"][0][0]
    for larger, smaller in rule["comparisons"]:
        deltas: dict[str, Decimal | None] = {}
        decided = True
        for task in plan.tasks:
            big_cell, small_cell = cells[f"{task['id']}/{larger}"], cells[f"{task['id']}/{smaller}"]
            decided &= min(len(big_cell["scores"]), len(small_cell["scores"])) >= plan.replicates
            big, small = big_cell["median"], small_cell["median"]
            deltas[task["id"]] = None if big is None or small is None else big - small
        keep = decided and all(d is not None and d >= margin for d in deltas.values())
        hurt = [t for t, d in deltas.items() if d is not None and d < 0]
        removed, replaced = condition_changes(plan, lock, larger, smaller)
        apply = selected == larger and decided and not keep
        if apply:
            selected = smaller
        comparisons.append(
            {
                "larger": larger,
                "smaller": smaller,
                "deltas": {task: None if delta is None else float(delta) for task, delta in deltas.items()},
                "min_margin": float(margin),
                "decision": "undecided" if not decided else ("keep" if keep else "drop"),
                "text": sorted(set(removed) | replaced.keys()),
                "apply": apply,
                "extra_text_hurt_on": hurt,
            }
        )
    deletes, replacements = condition_changes(plan, lock, full, selected)
    blocked = blocked_edits(repo, lock, set(deletes) | replacements.keys())
    result: Scorecard = {
        "cells": {name: stored_cell(cell) for name, cell in cells.items()},
        "comparisons": comparisons,
        "incomplete": incomplete,
        "selected_condition": selected,
        "blocked_paths": blocked,
        "delete": [] if blocked else deletes,
        "replace": {} if blocked else replacements,
    }
    write_json(plan.eval_dir / "scorecard.json", result)
    return result


def stored_cell(cell: GradedCell) -> ScoreCell:
    median = cell["median"]
    return {"scores": [float(score) for score in cell["scores"]], "median": None if median is None else float(median)}


def render(plan: Plan, result: Scorecard) -> str:
    """The scorecard as Markdown tables."""
    conditions = list(plan.conditions)
    lines = [
        "| Task | " + " | ".join(f"{c} median (scores)" for c in conditions) + " |",
        "| --- |" + " --- |" * len(conditions),
    ]
    for task in plan.tasks:
        row = []
        for condition in conditions:
            cell = result["cells"][f"{task['id']}/{condition}"]
            median = "n/a" if cell["median"] is None else f"{cell['median']:g}"
            row.append(f"{median} ({', '.join(f'{v:g}' for v in cell['scores'])})")
        lines.append(f"| {task['id']} | " + " | ".join(row) + " |")
    lines += [
        "",
        "| Comparison | Deltas by task | Margin | Decision | Text at stake | Extra text hurt on |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in result["comparisons"]:
        deltas = ", ".join(f"{t}: {d:+g}" if d is not None else f"{t}: n/a" for t, d in c["deltas"].items())
        lines.append(
            f"| {c['larger']} vs {c['smaller']} | {deltas} | {c['min_margin']:g} | {c['decision']} | "
            f"{', '.join(c['text']) or 'none'} | {', '.join(c['extra_text_hurt_on']) or 'none'} |"
        )
    if result["incomplete"]:
        lines += ["", "Incomplete: " + "; ".join(result["incomplete"])]
    lines += ["", f"Selected tested condition: {result['selected_condition']}"]
    if result["blocked_paths"]:
        lines += [
            "",
            "Edits withheld because the working tree differs from the tested baseline: "
            + ", ".join(result["blocked_paths"]),
        ]
    return "\n".join(lines) + "\n"


def require_audit(plan: Plan) -> None:
    if not (plan.eval_dir / "audit.json").exists():
        raise PlanError("run `audit` first; grading reads only runs the audit marked valid")


def sandbox_dir(plan: Plan) -> Path:
    record = plan.eval_dir / "sandbox.txt"
    if not record.exists():
        raise PlanError("no sandbox recorded; run `build` first")
    return Path(record.read_text(encoding="utf-8").strip())
