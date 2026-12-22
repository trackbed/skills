#!/usr/bin/env python3
"""Run-state helper for trackbed:pr:review-convergence.

The convergence policy used to describe the review archive walk, the remediation
commit boundary, and the cycle ledger as prose the orchestrator followed by hand.
This script owns those mechanical steps so they cannot be skipped or half-applied.

Subcommands:

  validate-archive --archive-key KEY
      Establish `.context/KEY/reviews/` without following symlinks, prove it is
      strictly below the repository root, and prove Git ignores it.

  ledger init --archive-key KEY --work-id ID --max-cycles N [--resume]
  ledger record --archive-key KEY --entry JSON
  ledger summary --archive-key KEY
      Maintain the run-scoped cycle ledger under the validated archive and
      summarize cycles, rounds, commits, per-gate agent launches, and the review
      profile. `--entry` takes one JSON object or a non-empty JSON array of them;
      an array is validated completely and appended in one write. A cycle entry
      with `"extra": true` records the policy's one extra cycle: it is accepted
      only when a nonzero budget is exactly used up, never as a sixth cycle, and
      never under a user-approved budget. `--resume` records that budget in the
      existing ledger: it keeps every entry and allows N cycles beyond those
      already used.

  profile --archive-key KEY --base-ref REF --risk-script PATH
          [--strict] [--depth balanced|full] [--raise balanced|full --reason TEXT]
      Run the plugin's deterministic risk-signals helper over the committed
      branch, map its floor to a review profile (low -> light, medium -> balanced,
      high -> full), apply the raising options, never lower a profile this run
      already recorded, and record the result in the ledger.

  commit-boundary --archive-key KEY --work-id ID --message MSG
                  [--scope-mode none|exact-files|containment] [--scope-path P ...]
                  -- PATH...
      Require this work item's ledger, classify every dirty path, stage only the
      named paths, commit, and prove the committed tree equals the staged tree that
      passed focused verification.

Exit codes: 0 success, 1 validation failure, 2 usage error, 3 commit hooks changed
the committed tree (the commit exists; focused verification must rerun).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import TypedDict, cast

SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
from atomic_write import AtomicWriteError, atomic_write  # noqa: E402
from risk_classification import TriageError  # noqa: E402
from risk_report import run_risk_report  # noqa: E402

ARCHIVE_KEYS = ("pr-review-convergence", "linear-issue-to-pr", "code-plan-to-pr")
LEDGER_NAME = "cycle-ledger.json"
ENTRY_KINDS = ("gate", "round", "cycle", "commit", "profile")
ROUND_KINDS = ("full", "delta", "closing", "validation-only")
SCOPE_MODES = ("none", "exact-files", "containment")
PROFILES = ("light", "balanced", "full")
# Extra-cycle ceiling; `ledger init` does not cap --max-cycles.
CYCLE_CEILING = 5
FLOOR_PROFILES = {"low": "light", "medium": "balanced", "high": "full"}
RISK_SCRIPT_NAME = "risk-signals.py"

EXIT_OK = 0
EXIT_VALIDATION = 1
EXIT_USAGE = 2
EXIT_HOOK_CHANGED_TREE = 3


class ValidationError(Exception):
    """A precondition the policy requires did not hold."""


class ReviewArchive(TypedDict):
    review_archive: str
    canonical: str


class LedgerEntry(TypedDict, total=False):
    """One ledger entry; `kind` decides which other fields it has, and a caller may add more.

    `_validate_entry` requires `gate` and `agents_launched` on a gate, `round_kind` on a round, and `commit` and `tree`
    on a commit. `select_profile` writes the profile fields. `_append_entries` sets `sequence`, `recorded_at`, and a
    cycle's `cycle` number.
    """

    kind: str
    sequence: int
    recorded_at: str
    gate: str
    agents_launched: int
    round_kind: str
    cycle: int
    extra: bool
    work_id: str
    commit: str
    tree: str
    paths: list[str]
    hook_changed_tree: bool
    profile: str
    floor: str
    hard_floor: str
    signals: list[str]
    reasons: list[str]
    merge_base: str
    policy_ref: str


class ResumedLedger(TypedDict, total=False):
    resumed: bool


class ConvergenceLedger(ResumedLedger):
    """The ledger file; `resumed` marks a user-approved budget, which allows no extra cycle."""

    work_id: str
    max_cycles: int
    started_at: str
    entries: list[LedgerEntry]


class LedgerStart(ResumedLedger):
    ledger: str
    work_id: str
    max_cycles: int


class LedgerReceipt(TypedDict):
    """`sequence` and `kind` describe the last entry of the batch; `recorded` counts the batch."""

    ledger: str
    sequence: int
    kind: str
    recorded: int


class CommitReference(TypedDict):
    commit: str
    tree: str


class LedgerSummary(TypedDict):
    """`agents_launched` is keyed by gate, and `profile` is the highest one recorded."""

    work_id: str | None
    max_cycles: int | None
    cycles_used: int
    extra_cycle: bool
    rounds: dict[str, int]
    agents_launched: dict[str, int]
    total_agents: int
    commits: list[CommitReference]
    profile: str | None
    review_cost_line: str


class ProfileSelection(TypedDict):
    """The line and file counts are copied from the risk report without a type check."""

    profile: str
    floor: str
    hard_floor: str
    signals: list[str]
    reasons: list[str]
    code_lines: object
    code_files: object
    merge_base: str
    policy_ref: str


class UncleanCommit(TypedDict, total=False):
    dirty_after_commit: list[str]


class CommitResult(UncleanCommit):
    """`tree` differs from `staged_tree` when a commit hook changed the verified tree."""

    commit: str
    tree: str
    staged_tree: str
    paths: list[str]
    hook_changed_tree: bool
    worktree_clean: bool


def git(*args: str, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if check and result.returncode != 0:
        raise ValidationError(f"git {' '.join(args)} failed: {result.stderr.strip() or result.returncode}")
    return result


def repository_root() -> Path:
    root = git("rev-parse", "--show-toplevel").stdout.strip()
    if not root:
        raise ValidationError("not inside a Git repository")
    return Path(root).resolve(strict=True)


def require_archive_key(key: str) -> str:
    if key not in ARCHIVE_KEYS:
        raise ValidationError(f"archive key {key!r} is not allowlisted; expected one of {', '.join(ARCHIVE_KEYS)}")
    return key


def _require_real_directory(component: Path, root: Path) -> None:
    if component.is_symlink():
        raise ValidationError(f"{component} is a symlink; the review archive must be built from real directories")
    if not component.is_dir():
        raise ValidationError(f"{component} exists but is not a directory")
    canonical = component.resolve(strict=True)
    if canonical == root or root not in canonical.parents:
        raise ValidationError(f"{component} resolves to {canonical}, which is not strictly below {root}")


def validate_archive(key: str) -> ReviewArchive:
    """Create the archive directory if needed, and prove it is a real, Git-ignored directory in the repository."""
    root = repository_root()
    relative = PurePosixPath(".context") / key / "reviews"
    walked = root
    for part in relative.parts:
        walked = walked / part
        if walked.is_symlink():
            raise ValidationError(f"{walked} is a symlink; refusing to use it as an archive component")
        if not walked.exists():
            try:
                walked.mkdir()
            except OSError as error:
                raise ValidationError(f"could not create {walked}: {error}") from error
        _require_real_directory(walked, root)
    archive = f"{relative.as_posix()}/"
    ignored = git("check-ignore", "-q", "--", archive, cwd=root, check=False)
    if ignored.returncode == 1:
        raise ValidationError(f"{archive} is not ignored by Git; add it to .gitignore before review")
    if ignored.returncode != 0:
        raise ValidationError(f"git check-ignore failed for {archive}: {ignored.stderr.strip()}")
    return {"review_archive": relative.as_posix(), "canonical": str(walked.resolve(strict=True))}


def ledger_path(key: str) -> Path:
    """The ledger's path, after validating the archive that holds it."""
    info = validate_archive(key)
    return Path(info["canonical"]) / LEDGER_NAME


def _load_ledger(path: Path) -> ConvergenceLedger:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValidationError(f"{path} is not a regular file")
    if not path.exists():
        raise ValidationError(f"{path} does not exist; run `ledger init` first")
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValidationError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValidationError(f"{path} is not a convergence ledger")
    return cast(ConvergenceLedger, data)


def _write_ledger(path: Path, data: ConvergenceLedger) -> None:
    atomic_write(path, json.dumps(data, indent=2, sort_keys=True) + "\n", mode=0o600)


def ledger_init(key: str, work_id: str, max_cycles: int, resume: bool = False) -> LedgerStart:
    """Start an empty ledger, replacing any earlier one; `resume` keeps it and allows `max_cycles` more cycles."""
    if max_cycles < 0:
        raise ValidationError("--max-cycles must be a nonnegative integer")
    path = ledger_path(key)
    if resume:
        existing = _load_ledger(path)
        if existing.get("work_id") != work_id:
            raise ValidationError(f"--resume continues the ledger of {existing.get('work_id')!r}, not {work_id!r}")
        cycles_used = sum(1 for entry in existing["entries"] if entry.get("kind") == "cycle")
        existing["max_cycles"] = cycles_used + max_cycles
        existing["resumed"] = True
        _write_ledger(path, existing)
        return {"ledger": str(path), "work_id": work_id, "max_cycles": existing["max_cycles"], "resumed": True}
    data: ConvergenceLedger = {
        "work_id": work_id,
        "max_cycles": max_cycles,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "entries": [],
    }
    _write_ledger(path, data)
    return {"ledger": str(path), "work_id": work_id, "max_cycles": max_cycles}


def _validate_entry(entry: object) -> LedgerEntry:
    if not isinstance(entry, dict):
        raise ValidationError("--entry must be a JSON object")
    kind = entry.get("kind")
    if kind not in ENTRY_KINDS:
        raise ValidationError(f"entry kind {kind!r} must be one of {', '.join(ENTRY_KINDS)}")
    if kind == "gate":
        if not isinstance(entry.get("gate"), str) or not entry["gate"]:
            raise ValidationError("gate entries require a non-empty `gate` string")
        launched = entry.get("agents_launched")
        if not isinstance(launched, int) or isinstance(launched, bool) or launched < 0:
            raise ValidationError("gate entries require a nonnegative integer `agents_launched`")
    if kind == "round":
        if entry.get("round_kind") not in ROUND_KINDS:
            raise ValidationError(f"round entries require `round_kind` in {', '.join(ROUND_KINDS)}")
    if kind == "commit":
        for field in ("commit", "tree"):
            if not isinstance(entry.get(field), str) or not entry[field]:
                raise ValidationError(f"commit entries require a non-empty `{field}` string")
    if kind == "profile":
        raise ValidationError("profile entries are recorded only by the `profile` subcommand")
    if "extra" in entry and (kind != "cycle" or not isinstance(entry["extra"], bool)):
        raise ValidationError("`extra` must be a boolean on a cycle entry")
    return cast(LedgerEntry, entry)


def _append_entries(key: str, entries: list[LedgerEntry]) -> LedgerReceipt:
    """Append validated entries in one write, or none of them when a cycle breaks the budget."""
    path = ledger_path(key)
    data = _load_ledger(path)
    cycles_used = sum(1 for existing in data["entries"] if existing.get("kind") == "cycle")
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    appended: list[LedgerEntry] = []
    for raw in entries:
        entry = raw.copy()
        entry["sequence"] = len(data["entries"]) + len(appended) + 1
        entry["recorded_at"] = recorded_at
        if entry["kind"] == "cycle":
            budget = int(data.get("max_cycles", 0))
            if entry.get("extra"):
                if data.get("resumed"):
                    raise ValidationError("a user-approved budget allows no extra cycle")
                if budget < 1:
                    raise ValidationError("this ledger has no remediation budget, so it allows no extra cycle")
                if budget >= CYCLE_CEILING:
                    raise ValidationError(
                        f"the budget of {budget} already reaches the ceiling of {CYCLE_CEILING} cycles, "
                        "so this ledger allows no extra cycle"
                    )
                if cycles_used != budget:
                    raise ValidationError(
                        f"the extra cycle is allowed only when the budget of {budget} is exactly used up "
                        f"({cycles_used} used)"
                    )
            elif cycles_used + 1 > budget:
                raise ValidationError(
                    f"cycle {cycles_used + 1} exceeds the budget of {budget}; the bounded stop must fire instead"
                )
            cycles_used += 1
            entry["cycle"] = cycles_used
        appended.append(entry)
    data["entries"].extend(appended)
    _write_ledger(path, data)
    last = appended[-1]
    return {"ledger": str(path), "sequence": last["sequence"], "kind": last["kind"], "recorded": len(appended)}


def ledger_record(key: str, entry_json: str) -> LedgerReceipt:
    """Record one JSON entry or a non-empty array of them, validating all before writing any."""
    try:
        parsed = json.loads(entry_json)
    except json.JSONDecodeError as error:
        raise ValidationError(f"--entry is not valid JSON: {error}") from error
    if isinstance(parsed, list):
        if not parsed:
            raise ValidationError("--entry array must contain at least one entry")
        entries = [_validate_entry(entry) for entry in parsed]
    else:
        entries = [_validate_entry(parsed)]
    return _append_entries(key, entries)


def ledger_summary(key: str) -> LedgerSummary:
    """Count the recorded cycles, rounds, and agent launches, and phrase them as one review-cost line."""
    path = ledger_path(key)
    data = _load_ledger(path)
    entries = data["entries"]
    rounds: dict[str, int] = {kind: 0 for kind in ROUND_KINDS}
    per_gate: dict[str, int] = {}
    commits: list[CommitReference] = []
    profile: str | None = None
    for entry in entries:
        kind = entry.get("kind")
        if kind == "round":
            rounds[entry["round_kind"]] += 1
        elif kind == "gate":
            per_gate[entry["gate"]] = per_gate.get(entry["gate"], 0) + int(entry["agents_launched"])
        elif kind == "commit":
            commits.append({"commit": entry["commit"], "tree": entry["tree"]})
        elif kind == "profile" and (profile is None or PROFILES.index(entry["profile"]) > PROFILES.index(profile)):
            profile = entry["profile"]
    cycles_used = sum(1 for entry in entries if entry.get("kind") == "cycle")
    extra_cycle = any(entry.get("kind") == "cycle" and entry.get("extra") for entry in entries)
    total_agents = sum(per_gate.values())
    total_rounds = sum(rounds.values())
    round_parts = ", ".join(f"{kind}×{count}" for kind, count in rounds.items() if count)
    gate_parts = ", ".join(f"{gate} {count}" for gate, count in sorted(per_gate.items()))
    line = f"Review cost: {total_agents} agents across {total_rounds} rounds ({round_parts or 'none'})"
    if gate_parts:
        line += f"; per gate: {gate_parts}"
    if profile:
        line += f"; profile {profile}"
    return {
        "work_id": data.get("work_id"),
        "max_cycles": data.get("max_cycles"),
        "cycles_used": cycles_used,
        "extra_cycle": extra_cycle,
        "rounds": rounds,
        "agents_launched": per_gate,
        "total_agents": total_agents,
        "commits": commits,
        "profile": profile,
        "review_cost_line": line,
    }


def _resolve_commit(root: Path, rev: str, label: str) -> str:
    if not rev or rev.startswith("-"):
        raise ValidationError(f"{label} {rev!r} must be a revision without a leading `-`")
    result = git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}", cwd=root, check=False)
    oid = result.stdout.strip()
    if result.returncode != 0 or not oid:
        raise ValidationError(f"{label} {rev!r} does not resolve to a commit")
    return oid


def select_profile(
    key: str,
    base_ref: str,
    risk_script: str,
    strict: bool,
    depth: str | None,
    raise_to: str | None,
    reason: str | None,
) -> ProfileSelection:
    """Choose the review profile from the branch's risk floor, record it in the ledger, and return it.

    `strict`, `depth`, and `raise_to` can only raise the floor's profile, and a profile an earlier call recorded is
    never lowered. `reasons` explains each step. Raise ValidationError when `raise_to` and `reason` are not given
    together, the base does not resolve, or the risk helper is not the plugin's own file or fails.
    """
    if (raise_to is None) != (reason is None or not reason.strip()):
        raise ValidationError("--raise and a non-empty --reason must be supplied together")
    path = ledger_path(key)
    data = _load_ledger(path)
    root = repository_root()
    base = _resolve_commit(root, base_ref, "--base-ref")
    merge_base = git("merge-base", "HEAD", base, cwd=root).stdout.strip()
    script_path = Path(risk_script)
    if script_path.name != RISK_SCRIPT_NAME or script_path.is_symlink() or not script_path.is_file():
        raise ValidationError(f"--risk-script must be the plugin's regular {RISK_SCRIPT_NAME} file")
    try:
        report = run_risk_report(script_path, merge_base, root=root)
    except (OSError, TriageError) as error:
        raise ValidationError(str(error)) from error
    policy_ref = report["policy"]["ref"]
    floor = report["floor"]
    profile = FLOOR_PROFILES[floor]
    reasons = [f"floor {floor} -> {profile}"]
    for option, value in (("--strict", "full" if strict else None), ("--depth", depth), ("--raise", raise_to)):
        if value and PROFILES.index(value) > PROFILES.index(profile):
            profile = value
            reasons.append(f"{option} {value}" + (f": {reason.strip()}" if option == "--raise" and reason else ""))
    earlier = [entry["profile"] for entry in data["entries"] if entry.get("kind") == "profile"]
    highest = max(earlier, key=PROFILES.index) if earlier else profile
    if PROFILES.index(highest) > PROFILES.index(profile):
        profile = highest
        reasons.append(f"kept earlier {profile}; a profile never lowers within a run")
    signals = [signal["id"] for signal in report["signals"]]
    totals = report["totals"]
    entry: LedgerEntry = {
        "kind": "profile",
        "profile": profile,
        "floor": floor,
        "hard_floor": report["hard_floor"],
        "signals": signals,
        "reasons": reasons,
        "merge_base": merge_base,
        "policy_ref": policy_ref,
    }
    _append_entries(key, [entry])
    return {
        "profile": profile,
        "floor": floor,
        "hard_floor": report["hard_floor"],
        "signals": signals,
        "reasons": reasons,
        "code_lines": totals.get("code_lines"),
        "code_files": totals.get("code_files"),
        "merge_base": merge_base,
        "policy_ref": policy_ref,
    }


def _normalize_path(raw: str) -> str:
    if not raw or raw.startswith("-") or raw.startswith("/") or "\\" in raw:
        raise ValidationError(f"path {raw!r} must be a relative repository path without a leading `-` or `/`")
    if any(ord(char) < 32 for char in raw):
        raise ValidationError(f"path {raw!r} contains control characters")
    parts = PurePosixPath(raw).parts
    if any(part in ("..", "") for part in parts) or parts[0] == ".":
        raise ValidationError(f"path {raw!r} must not contain `.` or `..` segments")
    return PurePosixPath(*parts).as_posix()


def _check_scope(path: str, mode: str, scope_paths: list[str]) -> None:
    if mode == "none":
        return
    if not scope_paths:
        raise ValidationError(f"--scope-mode {mode} requires at least one --scope-path")
    if mode == "exact-files":
        if path not in scope_paths:
            raise ValidationError(f"{path} is not one of the validated exact scope files")
        return
    for scope in scope_paths:
        if path == scope or path.startswith(scope.rstrip("/") + "/"):
            return
    raise ValidationError(f"{path} is outside every validated scope path")


def _dirty_paths(root: Path) -> list[str]:
    output = git("status", "--porcelain=v1", "-z", "--untracked-files=all", cwd=root).stdout
    records = output.split("\0")
    dirty: list[str] = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if not record:
            continue
        status, path = record[:2], record[3:]
        dirty.append(path)
        if status[0] in ("R", "C"):
            # Renames and copies carry the original path in the following record.
            index += 1
    return dirty


def commit_boundary(
    key: str,
    work_id: str,
    message: str,
    paths: list[str],
    scope_mode: str,
    scope_paths: list[str],
) -> tuple[CommitResult, int]:
    """Commit exactly the named dirty paths, record the commit, and return the result with its exit code.

    Raise ValidationError before staging when a path is outside the scope or unchanged, or when any other path is
    dirty. After the commit, the exit code reports leftover changes first, then a tree that a hook changed.
    """
    if not paths:
        raise ValidationError("commit-boundary requires at least one path after `--`")
    if work_id not in message:
        raise ValidationError("the commit message must include the work ID")
    normalized = [_normalize_path(path) for path in paths]
    if len(set(normalized)) != len(normalized):
        raise ValidationError("duplicate paths supplied")
    normalized_scope = [_normalize_path(path) for path in scope_paths]
    for path in normalized:
        _check_scope(path, scope_mode, normalized_scope)
    recorded_work_id = _load_ledger(ledger_path(key)).get("work_id")
    if recorded_work_id != work_id:
        raise ValidationError(f"the cycle ledger belongs to {recorded_work_id!r}, not {work_id!r}")
    root = repository_root()
    dirty = _dirty_paths(root)
    extras = sorted(set(dirty) - set(normalized))
    if extras:
        raise ValidationError(
            "dirty paths outside the remediation batch; stop instead of committing them: " + ", ".join(extras)
        )
    missing = sorted(set(normalized) - set(dirty))
    if missing:
        raise ValidationError("named paths have no changes to commit: " + ", ".join(missing))
    git("add", "--", *normalized, cwd=root)
    staged_tree = git("write-tree", cwd=root).stdout.strip()
    git("commit", "-q", "-m", message, cwd=root)
    commit = git("rev-parse", "HEAD", cwd=root).stdout.strip()
    committed_tree = git("rev-parse", "HEAD^{tree}", cwd=root).stdout.strip()
    hook_changed_tree = committed_tree != staged_tree
    remaining = _dirty_paths(root)
    entry: LedgerEntry = {
        "kind": "commit",
        "work_id": work_id,
        "commit": commit,
        "tree": committed_tree,
        "paths": normalized,
        "hook_changed_tree": hook_changed_tree,
    }
    ledger_record(key, json.dumps(entry))
    result: CommitResult = {
        "commit": commit,
        "tree": committed_tree,
        "staged_tree": staged_tree,
        "paths": normalized,
        "hook_changed_tree": hook_changed_tree,
        "worktree_clean": not remaining,
    }
    if remaining:
        result["dirty_after_commit"] = remaining
        return result, EXIT_VALIDATION
    if hook_changed_tree:
        return result, EXIT_HOOK_CHANGED_TREE
    return result, EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="convergence-state.py", description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest="command", required=True)

    archive = subparsers.add_parser("validate-archive", help="establish and prove the review archive")
    archive.add_argument("--archive-key", required=True)

    ledger = subparsers.add_parser("ledger", help="maintain the cycle ledger")
    ledger_sub = ledger.add_subparsers(dest="ledger_command", required=True)
    init = ledger_sub.add_parser("init")
    init.add_argument("--archive-key", required=True)
    init.add_argument("--work-id", required=True)
    init.add_argument("--max-cycles", required=True, type=int)
    init.add_argument("--resume", action="store_true", help="add an approved budget to the existing ledger")
    record = ledger_sub.add_parser("record")
    record.add_argument("--archive-key", required=True)
    record.add_argument("--entry", required=True, help="one JSON object or a non-empty JSON array of objects")
    summary = ledger_sub.add_parser("summary")
    summary.add_argument("--archive-key", required=True)

    profile = subparsers.add_parser("profile", help="choose and record the review profile from the risk floor")
    profile.add_argument("--archive-key", required=True)
    profile.add_argument("--base-ref", required=True, help="fetched base, e.g. refs/remotes/origin/main")
    profile.add_argument("--risk-script", required=True, help="the plugin's scripts/risk-signals.py")
    profile.add_argument("--strict", action="store_true")
    profile.add_argument("--depth", choices=PROFILES[1:])
    profile.add_argument("--raise", dest="raise_to", choices=PROFILES[1:])
    profile.add_argument("--reason")

    boundary = subparsers.add_parser("commit-boundary", help="stage and commit one verified remediation batch")
    boundary.add_argument("--archive-key", required=True)
    boundary.add_argument("--work-id", required=True)
    boundary.add_argument("--message", required=True)
    boundary.add_argument("--scope-mode", choices=SCOPE_MODES, default="none")
    boundary.add_argument("--scope-path", action="append", default=[])
    boundary.add_argument("paths", nargs="*", help="paths after `--`")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return EXIT_USAGE if error.code else EXIT_OK
    try:
        exit_code = EXIT_OK
        if args.command == "validate-archive":
            payload: Mapping[str, object] = validate_archive(require_archive_key(args.archive_key))
        elif args.command == "ledger":
            key = require_archive_key(args.archive_key)
            if args.ledger_command == "init":
                payload = ledger_init(key, args.work_id, args.max_cycles, args.resume)
            elif args.ledger_command == "record":
                payload = ledger_record(key, args.entry)
            else:
                payload = ledger_summary(key)
        elif args.command == "profile":
            payload = select_profile(
                require_archive_key(args.archive_key),
                args.base_ref,
                args.risk_script,
                args.strict,
                args.depth,
                args.raise_to,
                args.reason,
            )
        else:
            payload, exit_code = commit_boundary(
                require_archive_key(args.archive_key),
                args.work_id,
                args.message,
                args.paths,
                args.scope_mode,
                args.scope_path,
            )
    except (ValidationError, AtomicWriteError) as error:
        print(f"convergence-state: {error}", file=sys.stderr)
        return EXIT_VALIDATION
    json.dump(payload, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
