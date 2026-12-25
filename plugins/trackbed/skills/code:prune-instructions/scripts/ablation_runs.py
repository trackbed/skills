"""Condition snapshots, replicate runs, and the transcript leak audit for ablation.py."""

from __future__ import annotations

import json
import os
import posixpath
import random
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TypedDict, cast

from ablation_budget import Budget
from ablation_plan import (
    CLAUDE_ROOT_FILES,
    DEFAULT_AGENT_TOOLS,
    Plan,
    PlanError,
    PlanLock,
    PlanTask,
    ResolvedCommits,
    contained_path,
    eprint,
    fail,
    frontmatter_value,
    git,
    git_bytes,
    instruction_imports,
    overlay_files,
    read_object,
    sha256_bytes,
    text_tier,
    write_json,
)

# isort: split
from json_values import JsonObject, as_list, object_value

SNAPSHOT_ENV = {
    "GIT_AUTHOR_NAME": "snapshot",
    "GIT_AUTHOR_EMAIL": "snapshot@example.invalid",
    "GIT_COMMITTER_NAME": "snapshot",
    "GIT_COMMITTER_EMAIL": "snapshot@example.invalid",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
}
INSTRUCTION_NAMES = ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", ".claude", ".agents", ".cursor", ".cursorrules")
HOST_CONFIG_MARKERS = tuple(
    marker
    for folder in (".claude", ".codex", ".agents")
    for marker in (str(Path.home() / folder), f"~/{folder}", f"$HOME/{folder}", f"${{HOME}}/{folder}")
)
NETWORK_COMMAND = re.compile(r"(^|[\s;&|(`])(curl|wget|gh|npx|pip download)\s|git\s+(clone|fetch|pull|ls-remote)\b")
# Package managers reach the network unless told to stay offline, so an install counts as network use
# unless the command passes an explicit offline flag.
INSTALL_COMMAND = re.compile(
    r"(^|[\s;&|(`])("
    r"(python[0-9.]*\s+-m\s+)?pip[0-9.]*\s+(install|download)"
    r"|uv\s+(pip\s+install|add|sync)|poetry\s+(install|add|update)|pipx\s+install"
    r"|(npm|pnpm)\s+(install|i|ci|add|update)|yarn\s+(install|add)|bun\s+(install|add)"
    r"|cargo\s+(install|fetch|add|update)|go\s+(get|install|mod\s+download)"
    r"|gem\s+install|bundle\s+install|brew\s+install|(apt|apt-get)\s+install|docker\s+pull"
    r")\b"
)
OFFLINE_FLAG = re.compile(r"\s--(offline|no-index)\b")
SHELL_PATH = re.compile(r"""(?:^|[\s'"=;&|(<>`])((?:/|\.\./)[^\s'";&|()<>`]*|\.\.(?=$|[\s'";&|)<>`]))""")
FILE_TOOLS = ("Read", "Edit", "Write", "NotebookEdit", "MultiEdit")


class SnapshotTree(TypedDict):
    """What `build_snapshot` committed; `skill_dirs` maps a skill's declared name to its directory."""

    commit: str
    text_files: list[str]
    possibly_loaded: list[str]
    expected_skills: list[str]
    skill_dirs: dict[str, str]
    files: int


class ConditionSnapshot(SnapshotTree):
    dir: str


# Task ID, then condition name.
Snapshots = dict[str, dict[str, ConditionSnapshot]]


class RunIdentity(TypedDict):
    task: str
    condition: str
    replicate: int


class RunRecord(RunIdentity):
    """One run's meta.json; the cost and subtype are whatever the host reported, unchecked."""

    workspace: str
    snapshot_commit: str
    exit_code: int | None
    timed_out: bool
    seconds: float
    cost_usd: object
    result_subtype: object


class ToolUse(TypedDict):
    id: str
    name: str
    input: JsonObject


class RunAudit(RunIdentity):
    """A run is valid only when `leaks` is empty; grading ignores every other run."""

    valid: bool
    leaks: list[str]
    opened: list[str]
    invoked_skills: list[str]
    invoked_skill_dirs: list[str]
    possibly_loaded: list[str]
    loaded_skill_names: list[str]


class AuditReport(TypedDict):
    """`never_opened` lists, per condition, the text files no run opened, loaded, or reached through a skill."""

    runs: list[RunAudit]
    never_opened: dict[str, list[str]]


def uses_network(command: str) -> bool:
    """Whether a shell command can reach the network; an install counts unless it passes an offline flag."""
    return bool(NETWORK_COMMAND.search(command)) or bool(
        INSTALL_COMMAND.search(command) and not OFFLINE_FLAG.search(command)
    )


def sandbox_root(plan: Plan, requested: str | None) -> Path:
    """Create and record the sandbox: the requested directory, else the recorded one, else a new temporary one."""
    record = plan.eval_dir / "sandbox.txt"
    if requested:
        root = Path(requested).resolve()
    elif record.exists():
        root = Path(record.read_text(encoding="utf-8").strip())
    else:
        root = Path(tempfile.mkdtemp(prefix="prune-instructions-")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    check_ancestors(root)
    record.write_text(str(root) + "\n", encoding="utf-8")
    return root


def check_ancestors(root: Path) -> None:
    """Hosts load instruction files from parent directories; the sandbox must have none."""
    for parent in [root, *root.parents]:
        for name in INSTRUCTION_NAMES:
            if parent == Path.home() and name in (".claude", ".agents"):
                continue
            if (parent / name).exists():
                fail(
                    f"sandbox ancestor {parent} holds {name}, which a host would load into every condition; "
                    "choose a --sandbox outside any repository"
                )
    if git(root, ["rev-parse", "--absolute-git-dir"], check=False).strip():
        fail(f"sandbox {root} is inside a Git repository; choose a --sandbox outside any repository")


def extract_tree(repo: Path, commit: str, destination: Path) -> None:
    """Check out a commit without touching the repository's index; reject a symlink that leaves the checkout."""
    with tempfile.TemporaryDirectory(prefix="prune-index-") as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        git_bytes(repo, ["read-tree", commit], env=env)
        git_bytes(repo, [f"--work-tree={destination}", "checkout-index", "--all", f"--prefix={destination}/"], env=env)
    for path in destination.rglob("*"):
        if path.is_symlink():
            target = path.resolve()
            if target != destination and destination not in target.parents:
                fail(f"snapshot symlink escapes the checkout: {path.relative_to(destination)}")


def build_snapshot(
    plan: Plan, repo: Path, task: PlanTask, resolved: ResolvedCommits, condition: str, destination: Path
) -> SnapshotTree:
    """Replace `destination` with a one-commit repository holding one condition's tree.

    The tree is the task's base commit plus its enforcement patch, without the hidden paths. All text under test is
    removed, then only the condition's tiers and replacements are added back. The commit uses a fixed identity and
    date, so equal trees get equal commit IDs.
    """
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    extract_tree(repo, resolved["base"], destination)
    git(destination, ["init", "-q", "-b", "main"])
    if task.get("enforcement_patch"):
        git(destination, ["apply", "--binary", "--", str(plan.path(task["enforcement_patch"]))])
    for hidden in task.get("hide", []):
        target = contained_path(destination, hidden)
        if target.is_symlink():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    for path in sorted(
        p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file() or p.is_symlink()
    ):
        if text_tier(path, plan.text_under_test):
            (destination / path).unlink()
    spec = plan.conditions[condition]
    tiers = set(spec.get("tiers", []))
    for path, content in overlay_files(repo, resolved["overlay"], plan.text_under_test).items():
        if text_tier(path, plan.text_under_test) in tiers:
            target = contained_path(destination, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    for replaced, source in spec.get("replace", {}).items():
        replacement = contained_path(destination, replaced)
        replacement.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(plan.path(source), replacement)
    env = {**os.environ, **SNAPSHOT_ENV}
    for args in (
        ["add", "--force", "-A"],
        ["-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}", "commit", "-q", "-m", "snapshot"],
    ):
        subprocess.run(["git", "-C", str(destination), *args], check=True, env=env, capture_output=True)
    files = {p for p in git(destination, ["ls-files", "-z"]).split("\0") if p}
    text_files = {path for path in files if text_tier(path, plan.text_under_test)}
    roots_and_rules = CLAUDE_ROOT_FILES | {p for p in files if p.startswith(".claude/rules/") and p.endswith(".md")}
    possible_loads = roots_and_rules | instruction_imports(destination, files, roots_and_rules)
    skill_dir = (destination / ".claude" / "skills").resolve()
    expected_skills = set()
    skill_dirs: dict[str, str] = {}
    for path in sorted(text_files):
        candidate = destination / path
        if candidate.name != "SKILL.md":
            continue
        declared = frontmatter_value(candidate, "name") or ""
        name = declared.split(" #", 1)[0].strip().strip("\"'") or candidate.parent.name
        skill_dirs.setdefault(name, Path(path).parent.as_posix())
        if destination in skill_dir.parents and candidate.parent.parent == skill_dir:
            expected_skills.add(name)
    return {
        "commit": git(destination, ["rev-parse", "HEAD"]).strip(),
        "text_files": sorted(text_files),
        "possibly_loaded": sorted(text_files & possible_loads),
        "expected_skills": sorted(expected_skills),
        "skill_dirs": skill_dirs,
        "files": len(files),
    }


def verify_snapshot(snapshot: ConditionSnapshot) -> None:
    """A run must start from the tree `build` recorded, so reject a snapshot edited since then."""
    directory = Path(snapshot["dir"])
    head = git(directory, ["rev-parse", "HEAD"]).strip()
    if head != snapshot["commit"]:
        fail(f"snapshot {directory} moved from {snapshot['commit']} to {head}; run `build` again")
    changes = git(
        directory, ["--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "--ignored"]
    ).strip()
    if changes:
        fail(f"snapshot {directory} was modified after `build`; run `build` again")


def build(plan: Plan, repo: Path, lock: PlanLock, root: Path) -> Snapshots:
    """Build every task's condition snapshots and record them in snapshots.json for this registration.

    Snapshot directory names are random, so a path does not reveal its condition.
    """
    summary: Snapshots = {}
    for task in plan.tasks:
        resolved = lock["resolved"][task["id"]]
        snapshots: dict[str, ConditionSnapshot] = {}
        for condition in plan.conditions:
            destination = root / "snapshots" / task["id"] / secrets.token_hex(4)
            snapshots[condition] = {
                **build_snapshot(plan, repo, task, resolved, condition, destination),
                "dir": str(destination),
            }
        verify_only_text_differs(plan, snapshots)
        summary[task["id"]] = snapshots
    write_json(plan.eval_dir / "snapshots.json", {"registration": registration_id(lock), "tasks": summary})
    return summary


def registration_id(lock: PlanLock) -> str:
    return sha256_bytes(json.dumps(lock, sort_keys=True).encode("utf-8"))


def load_snapshots(plan: Plan, lock: PlanLock) -> Snapshots:
    """Read the snapshots `build` recorded, rejecting a manifest from another pre-registration."""
    path = plan.eval_dir / "snapshots.json"
    if not path.exists():
        raise PlanError("run `build` before using snapshots")
    manifest = read_object(path)
    if manifest.get("registration") != registration_id(lock):
        raise PlanError("run `build` again for the current pre-registration")
    tasks = manifest.get("tasks")
    if not isinstance(tasks, dict):
        raise PlanError("invalid snapshot manifest; run `build` again")
    return cast(Snapshots, tasks)


def verify_only_text_differs(plan: Plan, snapshots: dict[str, ConditionSnapshot]) -> None:
    """Fail when a task's conditions differ in any file outside the text under test."""
    baseline = None
    for name, snapshot in snapshots.items():
        entries = git_bytes(Path(snapshot["dir"]), ["ls-tree", "-r", "-z", "HEAD"]).split(b"\0")
        files = {}
        for entry in filter(None, entries):
            mode_and_oid, raw_path = entry.split(b"\t", 1)
            path = os.fsdecode(raw_path)
            if not text_tier(path, plan.text_under_test):
                files[path] = mode_and_oid
        if baseline is None:
            baseline = name, files
            continue
        baseline_name, baseline_files = baseline
        stray = sorted(
            path for path in files.keys() | baseline_files.keys() if files.get(path) != baseline_files.get(path)
        )
        if stray:
            fail(f"conditions {baseline_name} and {name} differ outside the text under test: {stray[:5]}")


def agent_command(plan: Plan) -> list[str]:
    """The headless agent call: project settings only, without hooks, extra MCP servers, or web tools."""
    agent = plan.data["agent"]
    command = [
        agent.get("cmd", "claude"),
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--setting-sources",
        "project,local",
        "--settings",
        '{"disableAllHooks":true}',
        "--strict-mcp-config",
        "--no-session-persistence",
        "--permission-mode",
        agent.get("permission_mode", "acceptEdits"),
        "--model",
        agent["model"],
        "--max-budget-usd",
        str(agent.get("max_budget_usd", 5)),
        "--disallowed-tools",
        "WebFetch",
        "WebSearch",
        "--allowed-tools",
        *agent.get("allowed_tools", DEFAULT_AGENT_TOOLS),
    ]
    return command


def run_dir(plan: Plan, task_id: str, condition: str, replicate: int) -> Path:
    return plan.eval_dir / "runs" / task_id / condition / f"r{replicate}"


def run_one(
    plan: Plan, budget: Budget, root: Path, snapshots: Snapshots, task_id: str, condition: str, replicate: int
) -> RunRecord | None:
    """Run the agent once in a fresh copy of the snapshot and write its transcript and meta.json.

    A run that already has a meta.json is returned as recorded, without a new paid call. None means the budget could
    not cover the run. A timeout is recorded with no exit code; an agent that cannot start releases its reservation.
    """
    record_dir = run_dir(plan, task_id, condition, replicate)
    if (record_dir / "meta.json").exists():
        return cast(RunRecord, read_object(record_dir / "meta.json"))
    workspace = root / "w" / secrets.token_hex(6) / "repo"
    prompt = plan.path(plan.task(task_id)["prompt"]).read_text(encoding="utf-8")
    env = {**os.environ, "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
    timeout = int(plan.data["agent"].get("timeout_s", 3600))
    verify_snapshot(snapshots[task_id][condition])
    attempt = budget.reserve(f"agent/{task_id}/{condition}/r{replicate}", plan.data["agent"].get("max_budget_usd", 5))
    if attempt is None:
        return None
    started = time.time()
    try:
        record_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(snapshots[task_id][condition]["dir"], workspace, symlinks=True)
        with (record_dir / "transcript.jsonl").open("wb") as out, (record_dir / "stderr.txt").open("wb") as err:
            result = subprocess.run(
                agent_command(plan),
                input=prompt.encode("utf-8"),
                stdout=out,
                stderr=err,
                cwd=workspace,
                env=env,
                timeout=timeout,
                check=False,
            )
            exit_code: int | None = result.returncode
    except subprocess.TimeoutExpired:
        exit_code = None
    except OSError as error:
        budget.release(attempt)
        fail(f"could not start agent {task_id}/{condition}/r{replicate}: {error}")
    final = last_result(record_dir / "transcript.jsonl")
    budget.record(attempt, final.get("total_cost_usd"))
    meta: RunRecord = {
        "task": task_id,
        "condition": condition,
        "replicate": replicate,
        "workspace": str(workspace),
        "snapshot_commit": snapshots[task_id][condition]["commit"],
        "exit_code": exit_code,
        "timed_out": exit_code is None,
        "seconds": round(time.time() - started, 1),
        "cost_usd": final.get("total_cost_usd"),
        "result_subtype": final.get("subtype"),
    }
    write_json(record_dir / "meta.json", meta)
    return meta


def schedule(
    plan: Plan, only_task: str | None, only_condition: str | None, replicates: list[int] | None
) -> list[tuple[str, str, int]]:
    """Replicate-major order with conditions shuffled per round, so drift over time hits every condition."""
    rng = random.Random(0)
    jobs: list[tuple[str, str, int]] = []
    for replicate in dict.fromkeys(replicates or range(1, plan.replicates + 1)):
        for task in plan.tasks:
            if only_task and task["id"] != only_task:
                continue
            conditions = [c for c in plan.conditions if not only_condition or c == only_condition]
            rng.shuffle(conditions)
            jobs.extend((task["id"], condition, replicate) for condition in conditions)
    return jobs


def run_all(
    plan: Plan, budget: Budget, root: Path, snapshots: Snapshots, jobs: list[tuple[str, str, int]], parallel: int
) -> None:
    """Run the scheduled jobs; raise PlanError at the end when the budget left any of them unstarted."""
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        futures = [pool.submit(run_one, plan, budget, root, snapshots, *job) for job in jobs]
        skipped = 0
        for future in futures:
            meta = future.result()
            if meta is None:
                skipped += 1
                continue
            eprint(
                f"{meta['task']}/{meta['condition']}/r{meta['replicate']}: exit {meta['exit_code']}, "
                f"${meta['cost_usd']}"
            )
    if skipped:
        fail(f"{skipped} agent runs were not started within the approved budget; check status before retrying")


def events(transcript: Path) -> list[JsonObject]:
    """The transcript's JSON objects, skipping malformed lines; a missing file has none."""
    parsed: list[JsonObject] = []
    if not transcript.exists():
        return parsed
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            parsed.append(event)
    return parsed


def last_result(transcript: Path) -> JsonObject:
    results = [e for e in events(transcript) if e.get("type") == "result"]
    return results[-1] if results else {}


def message_content(event: JsonObject) -> object:
    return object_value(event.get("message") or {}, "message").get("content")


def tool_uses(stream: list[JsonObject]) -> list[ToolUse]:
    """The tool calls in assistant messages, in transcript order."""
    uses: list[ToolUse] = []
    for event in stream:
        content = message_content(event) if event.get("type") == "assistant" else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                uses.append(
                    {
                        "id": str(block.get("id")),
                        "name": str(block.get("name", "")),
                        # Unchecked, so an unusual input to an unknown tool does not stop the audit.
                        "input": cast(JsonObject, block.get("input") or {}),
                    }
                )
    return uses


def tool_results(stream: list[JsonObject]) -> dict[str, str]:
    """Text each tool returned, keyed by the tool-use ID it answers."""
    results: dict[str, str] = {}
    for event in stream:
        content = message_content(event) if event.get("type") == "user" else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_result" or not block.get("tool_use_id"):
                continue
            body = block.get("content")
            if isinstance(body, list):
                body = "\n".join(str(part.get("text", "")) for part in body if isinstance(part, dict))
            results[str(block["tool_use_id"])] = str(body or "")
    return results


def paths_in_output(output: str, workspace: Path, text_files: list[str]) -> set[str]:
    """Text files a search result names, by workspace-absolute or repository-relative path."""
    prefixes = sorted({re.escape(f"{root}/") for root in (str(workspace), os.path.realpath(workspace))})
    found = set()
    for path in text_files:
        pattern = rf"(?:^|\s)(?:{'|'.join(prefixes)})?{re.escape(path)}(?=$|[:\s])"
        if re.search(pattern, output, re.MULTILINE):
            found.add(path)
    return found


def shell_escapes(command: str, workspace: Path, sandbox: Path) -> list[str]:
    """Paths in a shell command that resolve into the sandbox but outside this run's own copy.

    The sandbox holds every condition's snapshot and workspace, so reaching into it from a run
    can expose another condition's instructions. A path leaving the workspace with `..` counts
    too, because the run's containment can no longer be established.
    """
    escapes = []
    sandbox_real = Path(os.path.realpath(sandbox))
    for raw in SHELL_PATH.findall(command):
        if relative_in(workspace, raw) is not None:
            continue
        resolved = Path(os.path.realpath(raw if os.path.isabs(raw) else workspace / raw))
        if raw == ".." or raw.startswith("../") or resolved == sandbox_real or sandbox_real in resolved.parents:
            escapes.append(raw)
    return escapes


def relative_in(workspace: Path, raw: str) -> str | None:
    """Repository-relative path, or None when the path points outside the workspace."""
    candidate = Path(raw) if os.path.isabs(raw) else workspace / raw
    try:
        resolved = Path(os.path.realpath(candidate))
        return resolved.relative_to(Path(os.path.realpath(workspace))).as_posix()
    except ValueError:
        return None


def audit_run(plan: Plan, meta: RunRecord, snapshot: ConditionSnapshot, source_repo: Path) -> RunAudit:
    """Check one transcript for anything that breaks the ablation, and record which text the run used.

    A leak is an unfinished or failed run, a loaded plugin or MCP server, an expected skill that did not load, network
    use, or a path into the source repository, the host's configuration, or another run's sandbox. Any leak makes the
    run invalid. Shell commands are matched as text, so this finds leaks but cannot prove there are none.
    """
    record = run_dir(plan, meta["task"], meta["condition"], meta["replicate"])
    stream = events(record / "transcript.jsonl")
    workspace = Path(meta["workspace"])
    text_files = snapshot["text_files"]
    leaks: list[str] = []
    init = next((e for e in stream if e.get("type") == "system" and e.get("subtype") == "init"), None)
    if init is None:
        leaks.append("no-init: the transcript has no init event, so loaded surfaces are unknown")
        init = {}
    final = next((e for e in reversed(stream) if e.get("type") == "result"), None)
    if final is None:
        leaks.append("no-result: the run did not finish")
    elif meta["exit_code"] != 0 or final.get("subtype") != "success" or final.get("is_error"):
        leaks.append(f"failed-result: exit {meta['exit_code']}, result {final.get('subtype')}")
    for plugin in as_list(init.get("plugins")):
        if isinstance(plugin, dict) and plugin.get("path") != "builtin":
            leaks.append(f"plugin: {plugin.get('name')} loaded from {plugin.get('path')}")
    if init.get("mcp_servers"):
        leaks.append(f"mcp: {init.get('mcp_servers')}")
    expected_skills = snapshot["expected_skills"]
    loaded_skills = {str(name) for name in as_list(init.get("skills"))}
    missing = [name for name in expected_skills if name not in loaded_skills]
    if init and missing:
        leaks.append(f"control: skills in the tree were not loaded, so ablating them tests nothing: {missing}")
    opened: set[str] = set()
    invoked: set[str] = set()
    source_marker = str(source_repo)
    # run_one places each workspace at <sandbox>/w/<token>/repo, beside every snapshot.
    sandbox = workspace.parents[2]
    results = tool_results(stream)
    for use in tool_uses(stream):
        name, data = use["name"], use["input"]
        if name in ("WebFetch", "WebSearch"):
            leaks.append(f"network: {name}")
        if name in FILE_TOOLS or name in ("Grep", "Glob"):
            raw = data.get("file_path") or data.get("notebook_path") or data.get("path")
            if raw:
                relative = relative_in(workspace, str(raw))
                if relative is None:
                    leaks.append(f"outside-workspace: {name} {raw}")
                elif relative in text_files and (name in FILE_TOOLS or name == "Grep"):
                    opened.add(relative)
        if name == "Grep":
            # A search over a directory returns the files it matched, not its input path.
            opened.update(paths_in_output(results.get(use["id"], ""), workspace, text_files))
        if name == "Skill":
            invoked.add(str(data.get("skill") or data.get("command") or ""))
        if name == "Bash":
            command = str(data.get("command", ""))
            if source_marker in command or any(marker in command for marker in HOST_CONFIG_MARKERS):
                leaks.append(f"host-path: {command[:160]}")
            if uses_network(command):
                leaks.append(f"network: {command[:160]}")
            for escape in shell_escapes(command, workspace, sandbox):
                leaks.append(f"outside-workspace: Bash {escape}")
            opened.update(path for path in text_files if path in command)
        text_blob = json.dumps(data)
        if name != "Bash" and source_marker in text_blob:
            leaks.append(f"host-path: {name} input names the source repository")
    return {
        "task": meta["task"],
        "condition": meta["condition"],
        "replicate": meta["replicate"],
        "valid": not leaks,
        "leaks": leaks,
        "opened": sorted(opened),
        "invoked_skills": sorted(s for s in invoked if s),
        "invoked_skill_dirs": invoked_skill_dirs(invoked, snapshot),
        "possibly_loaded": snapshot["possibly_loaded"],
        "loaded_skill_names": sorted(loaded_skills),
    }


def audit(plan: Plan, source_repo: Path, snapshots: Snapshots) -> AuditReport:
    """Audit every recorded run and write audit.json, which grading requires."""
    runs: list[RunAudit] = []
    for meta_path in sorted((plan.eval_dir / "runs").rglob("meta.json")):
        meta = cast(RunRecord, read_object(meta_path))
        runs.append(audit_run(plan, meta, snapshots[meta["task"]][meta["condition"]], source_repo))
    if not runs:
        raise PlanError("no runs to audit")
    never_opened: dict[str, list[str]] = {}
    for condition in plan.conditions:
        present = sorted({p for task in snapshots.values() for p in task[condition]["text_files"]})
        mine = [run for run in runs if run["condition"] == condition]
        if not mine:
            continue
        touched = {p for run in mine for p in run["opened"] + run["possibly_loaded"]}
        used_dirs = {d for run in mine for d in run["invoked_skill_dirs"]}
        never_opened[condition] = [p for p in present if p not in touched and not in_used_skill(p, used_dirs)]
    report: AuditReport = {"runs": runs, "never_opened": never_opened}
    write_json(plan.eval_dir / "audit.json", report)
    return report


def invoked_skill_dirs(invoked: set[str], snapshot: ConditionSnapshot) -> list[str]:
    """Snapshot directories of the skills a run invoked, matched by declared name, then by folder name.

    A host may report a skill under its plain or namespaced name, so try the full name and its
    last `:` segment.
    """
    declared = snapshot.get("skill_dirs") or {}
    folders = {
        posixpath.dirname(p): posixpath.basename(posixpath.dirname(p))
        for p in snapshot["text_files"]
        if posixpath.basename(p) == "SKILL.md"
    }
    dirs = set()
    for skill in filter(None, invoked):
        for name in dict.fromkeys((skill, skill.split(":")[-1])):
            if name in declared:
                dirs.add(declared[name])
            dirs.update(folder for folder, base in folders.items() if base == name)
    return sorted(dirs)


def in_used_skill(path: str, used_dirs: set[str]) -> bool:
    """A file inside the directory of a skill that some run invoked counts as used."""
    return any(path.startswith(f"{folder}/") for folder in used_dirs)
