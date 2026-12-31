#!/usr/bin/env python3
"""Survey a repository and build the launch messages for trackbed:workflow:plan-investigations.

  investigations.py survey
      Print counts from Git's file names and recent history on the default branch, earlier audit reports, and
      every investigation in references/investigations.json with whether it applies here.
  investigations.py messages [--agent claude|codex] --item ID PATH [--item ...]
      Print each picked investigation's first message and workspace name. PATH is '' for the whole repository.

The skill copies a message unchanged into a new workspace, where it counts as the user's own. The message therefore
holds only text shipped with the skill and a path that exists in the repository. The helper reads no file contents
outside the plugin, writes nothing, and contacts no network. It prints one JSON document. Exit codes: 0 `ok`;
1 `blocked`; 2 `error`.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from command_gates import GatedCommands, JsonArgumentParser, Stop, decode, emit, usage_error  # noqa: E402
from json_values import JsonObject, as_str, object_list_field, object_value  # noqa: E402

REFERENCES = Path(__file__).resolve().parent.parent / "references"
COMMANDS = GatedCommands(report_argv=False)
HISTORY_DAYS = 90
# code:learn-from-fixes stops to ask above 40 merged changes; the margin covers merges before the run starts.
MAX_FIX_WINDOW_COMMITS = 35
FIX_WINDOWS = (90, 60, 30, 14, 7)
MAX_ITEMS = 8
TOP = 8

AREA_RE = re.compile(r"[A-Za-z0-9_@.][A-Za-z0-9_@.+/-]*")
FIX_RE = re.compile(r"^(?:fix|hotfix|revert)\b|\b(?:bug|bugfix|crash|hotfix|regression)\b", re.IGNORECASE)
TEST_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|specs?|e2e|cypress)/|[._-](?:test|spec|cy)\.[a-z]+$|(?:^|/)test_[^/]+$|_test\.[a-z]+$",
    re.IGNORECASE,
)
AGENT_CONFIG_RE = re.compile(
    r"(?:^|/)(?:AGENTS|CLAUDE|GEMINI)\.md$|(?:^|/)(?:\.claude|\.agents|\.codex|\.cursor)/|(?:^|/)SKILL\.md$"
    r"|(?:^|/)\.mcp\.json$|(?:^|/)\.(?:cursor|windsurf)rules$|^\.github/copilot-instructions\.md$"
)
SURFACE_RE = re.compile(
    r"auth|login|session|token|permission|password|webhook|middleware|upload|payment|billing|(?:^|/)api/|routes?\b"
    r"|controllers?\b|(?:^|/)\.github/workflows/|Dockerfile|\.tf$",
    re.IGNORECASE,
)
VENDORED = {"node_modules", "vendor", "third_party", "dist", "build", ".yarn"}
MANIFESTS = {
    "package.json", "pyproject.toml", "requirements.txt", "Pipfile", "Cargo.toml", "go.mod", "Gemfile",
    "composer.json", "pom.xml", "build.gradle", "build.gradle.kts", "Package.swift", "pubspec.yaml", "mix.exs",
}  # fmt: skip
UI_SUFFIXES = {".tsx", ".jsx", ".vue", ".svelte", ".astro", ".swift", ".dart"}
CODE_SUFFIXES = UI_SUFFIXES | {
    ".ts", ".js", ".mjs", ".cjs", ".py", ".rb", ".go", ".rs", ".java", ".kt", ".scala", ".cs", ".php", ".c", ".h",
    ".cc", ".cpp", ".hpp", ".m", ".mm", ".ex", ".exs", ".erl", ".clj", ".lua", ".sh", ".bash", ".zsh", ".sql",
}  # fmt: skip
# What code:copy-review reads, except its `app/` and `routes/` folders, which often hold only server code.
UI_RE = re.compile(
    r"\.(?:html|hbs|ejs|pug)$|\.component\.ts$|(?:^|/)(?:pages|views|screens)/"
    r"|(?:^|/)(?:locales|i18n|translations)/.*\.json$",
    re.IGNORECASE,
)


def load_investigations() -> list[JsonObject]:
    table = object_value(json.loads((REFERENCES / "investigations.json").read_text(encoding="utf-8")), "table")
    return object_list_field(table, "investigations")


def git(root: Path | None, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    return decode(COMMANDS.git(root, "--literal-pathspecs", *args, ok=ok).stdout)


def resolve_root() -> Path:
    try:
        return Path(git(None, "rev-parse", "--show-toplevel").strip())
    except Stop as stop:
        raise Stop("not_a_repository", "Run this inside a Git repository; the survey reads Git history.") from stop


def resolve_commit(root: Path, ref: str) -> str:
    return git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}", ok=(0, 1)).strip()


def resolve_ref(root: Path) -> tuple[str, str]:
    """Pick the tip a new workspace is expected to start from, using cached refs only."""
    default = os.environ.get("CONDUCTOR_DEFAULT_BRANCH", "")
    names = [f"origin/{default}"] if default else []
    for ref in (*names, "origin/HEAD", "origin/main", "origin/master", "HEAD"):
        commit = resolve_commit(root, ref)
        if commit:
            return ref, commit
    raise Stop("no_commits", "This repository has no commits to survey.")


def list_files(root: Path, commit: str) -> list[str]:
    names = git(root, "ls-tree", "-r", "-z", "--name-only", commit).split("\0")
    return [name for name in names if name and not VENDORED.intersection(PurePosixPath(name).parts[:-1])]


def folder_of(path: str) -> str:
    """The first two folders of a path; the skill narrows one that is too large for a bug hunt."""
    return "/".join(PurePosixPath(path).parts[:-1][:2]) or "."


def ranked(counter: Counter[str]) -> list[JsonObject]:
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return [{"path": path, "fixes": count} for path, count in ordered[:TOP]]


def read_history(root: Path, commit: str, files: Iterable[str]) -> JsonObject:
    """Count recent commits and fixes, and where the fixes landed among code files that still exist."""
    current = {path for path in files if is_code(path) and not TEST_RE.search(path)}
    log = git(
        root, "log", "--no-merges", f"--since={HISTORY_DAYS} days ago", "-z", "--format=%x01%s", "--name-only", commit
    )
    commits = fixes = 0
    folders: Counter[str] = Counter()
    sizes = Counter(folder_of(path) for path in current)
    paths: Counter[str] = Counter()
    for record in log.split("\x01")[1:]:
        subject, *names = record.replace("\n", "\0").split("\0")
        commits += 1
        if not FIX_RE.search(subject):
            continue
        fixes += 1
        touched = {name for name in names if name in current}
        paths.update(touched)
        folders.update({folder_of(name) for name in touched})
    return {
        "days": HISTORY_DAYS,
        "commits": commits,
        "fixes": fixes,
        "most_fixed_folders": [{**row, "code_files": sizes[as_str(row["path"])]} for row in ranked(folders)],
        "most_fixed_files": ranked(paths),
    }


def fix_window(root: Path, commit: str) -> str:
    """The longest window code:learn-from-fixes reads without asking, or the shortest one when all are too long."""
    for days in FIX_WINDOWS:
        merged = git(root, "rev-list", "--first-parent", "--count", f"--since={days} days ago", commit)
        if int(merged) <= MAX_FIX_WINDOW_COMMITS:
            break
    return f"{days} days ago"


def is_code(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in CODE_SUFFIXES


def is_ui(path: str) -> bool:
    shown = PurePosixPath(path).suffix.lower() in UI_SUFFIXES or UI_RE.search(path)
    return bool(shown) and not TEST_RE.search(path)


def earlier_reports(root: Path, table: Iterable[JsonObject]) -> list[JsonObject]:
    """Reports from earlier runs, by name and age only."""
    now = datetime.now(timezone.utc)
    found: list[JsonObject] = []
    names = dict.fromkeys(as_str(entry.get("report")) for entry in table if entry.get("report"))
    for name in names:
        for path in (root / name, root / ".context" / name):
            if path.is_file() and not path.is_symlink():
                modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
                found.append({"path": str(path), "days_old": max(0, (now - modified).days)})
    return found


def misfit(investigation_id: str, counts: dict[str, int], fixes: int) -> str:
    """Why an investigation has nothing to read here, or an empty string when it applies."""
    needs = {
        "bug-hunt": (counts["code_files"], "no source files"),
        "refactor": (counts["code_files"], "no source files"),
        "weaknesses": (counts["code_files"], "no source files"),
        "tests": (counts["test_files"], "no test files"),
        "dependencies": (counts["dependency_manifests"], "no dependency manifest"),
        "agent-config": (counts["agent_config_files"], "no agent configuration"),
        "ui-copy": (counts["ui_files"], "no UI files"),
        "fix-lessons": (fixes, f"no commits that look like fixes in {HISTORY_DAYS} days"),
    }
    count, reason = needs.get(investigation_id, (1, ""))
    return "" if count else reason


def survey() -> JsonObject:
    """Describe the default branch and say which investigations have something to read there."""
    root = resolve_root()
    ref, commit = resolve_ref(root)
    files = list_files(root, commit)
    table = load_investigations()
    history = read_history(root, commit, files)
    tests = [path for path in files if is_code(path) and TEST_RE.search(path)]
    counts = {
        "files": len(files),
        "code_files": sum(1 for path in files if is_code(path)) - len(tests),
        "test_files": len(tests),
        "ui_files": sum(1 for path in files if is_ui(path)),
        "dependency_manifests": sum(1 for path in files if PurePosixPath(path).name in MANIFESTS),
        "agent_config_files": sum(1 for path in files if AGENT_CONFIG_RE.search(path)),
        "security_surface_files": sum(1 for path in files if SURFACE_RE.search(path) and not TEST_RE.search(path)),
    }
    fixes = history["fixes"]
    entries: list[JsonObject] = []
    for entry in table:
        reason = misfit(as_str(entry["id"]), counts, fixes if isinstance(fixes, int) else 0)
        entries.append(
            {
                "id": entry["id"],
                "title": entry["title"],
                "skill": entry.get("skill"),
                "cost": entry["cost"],
                "finds": entry["finds"],
                "note": entry.get("note"),
                "accepts_path": "path_args" in entry,
                "applies": not reason,
                "reason": reason or None,
            }
        )
    return {
        "message": f"Surveyed {len(files)} files on {ref}.",
        "ref": ref,
        "commit": commit,
        "head_differs": resolve_commit(root, "HEAD") != commit,
        "shallow": git(root, "rev-parse", "--is-shallow-repository").strip() == "true",
        "signals": {**counts, "history": history, "earlier_reports": earlier_reports(root, table)},
        "investigations": entries,
    }


def validate_path(path: str, investigation_id: str, files: Sequence[str]) -> str:
    """Accept only a repository path that is safe as one unquoted word in a launch message."""
    path = path.rstrip("/")
    parts = PurePosixPath(path).parts
    if not AREA_RE.fullmatch(path) or ".." in parts:
        good = [str(parent) for parent in PurePosixPath(path).parents if AREA_RE.fullmatch(str(parent))]
        nearest = next((parent for parent in good if parent != "." and ".." not in PurePosixPath(parent).parts), "")
        hint = f"Use the parent folder {nearest!r}." if nearest else "Leave the path empty."
        raise usage_error("path_unsafe", f"{path!r} cannot go in a launch message. {hint}")
    folder = any(name.startswith(f"{path}/") for name in files)
    if not folder and path not in files:
        raise usage_error("path_unknown", f"{path!r} does not exist on the surveyed branch.")
    if investigation_id == "fix-lessons" and not folder:
        raise usage_error("path_not_folder", f"{path!r} is a file; this investigation needs a folder.")
    return path


def build_message(entry: JsonObject, path: str, agent: str, window: str) -> JsonObject:
    """Fill one table entry's command, or its brief, with a path that validate_path accepted."""
    scope = f" in {path}" if path else ""
    result: JsonObject = {
        "id": entry["id"],
        "path": path or None,
        "workspace_name": f"Investigation {datetime.now().date().isoformat()}: {entry['title']}{scope}",
    }
    if "brief" in entry:
        brief = (REFERENCES / as_str(entry["brief"])).read_text(encoding="utf-8")
        area = f"`{path}`" if path else "all"
        result["message"] = brief.replace("{scope}", area).strip()
        result["typed_command"] = None
        return result
    skill = as_str(entry["skill"])
    scoped = as_str(entry["path_args"]) if path else as_str(entry.get("full_args"))
    words = f"{as_str(entry.get('args'))} {scoped}".strip().replace("{path}", path).replace("{fix_window}", window)
    typed = {"claude": f"/trackbed:{skill}", "codex": f"$trackbed:{skill}"}
    # Claude Code expands a message sent from another session only under the plugin-qualified skill name.
    sent = {"claude": f"/trackbed:{skill.replace(':', '-')}", "codex": typed["codex"]}
    result["message"] = f"{sent[agent]} {words}".strip()
    result["typed_command"] = f"{typed[agent]} {words}".strip()
    return result


def messages(items: Sequence[Sequence[str]], agent: str) -> JsonObject:
    """Validate every picked item before building any message, so a refusal starts nothing."""
    if len(items) > MAX_ITEMS:
        raise usage_error("too_many_items", f"Start at most {MAX_ITEMS} investigations at once.")
    root = resolve_root()
    _, commit = resolve_ref(root)
    files = list_files(root, commit)
    table = {as_str(entry["id"]): entry for entry in load_investigations()}
    window = fix_window(root, commit)
    results: list[JsonObject] = []
    seen: set[tuple[str, str]] = set()
    for investigation_id, raw_path in items:
        entry = table.get(investigation_id)
        if entry is None:
            raise usage_error("investigation_unknown", f"{investigation_id!r} is not one of {', '.join(table)}.")
        path = validate_path(raw_path, investigation_id, files) if raw_path else ""
        if path and "path_args" not in entry:
            raise usage_error("path_unsupported", f"{investigation_id} always covers the whole repository.")
        if (investigation_id, path) in seen:
            raise usage_error("item_duplicate", f"{investigation_id} {path} is listed more than once.")
        seen.add((investigation_id, path))
        results.append(build_message(entry, path, agent, window))
    return {"message": f"Built {len(results)} messages.", "results": results}


def main(argv: Sequence[str] | None = None) -> int:
    parser = JsonArgumentParser(prog="investigations.py", description="Plan investigations of a repository.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)
    commands.add_parser("survey", help="Print the repository's signals and which investigations apply.")
    messages_parser = commands.add_parser("messages", help="Print the first message of each picked investigation.")
    messages_parser.add_argument("--agent", choices=("claude", "codex"), default="claude")
    messages_parser.add_argument("--item", nargs=2, action="append", required=True, metavar=("ID", "PATH"))
    try:
        args = parser.parse_args(argv)
        return emit("ok", survey() if args.command == "survey" else messages(args.item, args.agent))
    except Stop as stop:
        return emit(stop.status, {"reason": stop.reason, "message": stop.message, **stop.details})


if __name__ == "__main__":
    sys.exit(main())
