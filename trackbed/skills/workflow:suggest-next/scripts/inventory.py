#!/usr/bin/env python3
"""Read-only inventory for trackbed:workflow:suggest-next.

  inventory.py --plugin-root ROOT [--workdir DIR]

Prints one JSON document with:

- the installed plugin's name, host, and command prefix, from its `.codex-plugin` or `.claude-plugin` manifest;
- every installed skill the user can start, from the frontmatter of `ROOT/skills/*/SKILL.md`;
- the known workflow artifacts present under DIR, matched by catalog path only, with their producer and
  the skills that continue from each stage. Protected root paths also match under DIR/.context/.

The helper reads only plugin manifests, `SKILL.md` frontmatter, the artifact catalog, the stage table,
and file names under DIR. It never reads workspace file contents and never writes. Exit codes: 0 `ok`; 2 `error`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TypedDict, cast

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from json_values import (  # noqa: E402
    JsonObject,
    as_object,
    object_list_value,
    object_value,
    string_list_field,
    string_value,
)

SCHEMA_VERSION = 1
SELF_NAME = "workflow:suggest-next"
STAGE_TABLE = Path(__file__).resolve().parent.parent / "references" / "artifact-stages.json"
CATALOG = Path("shared/workflow-artifacts/references/workflow-artifacts.json")
MAX_PATHS_PER_ARTIFACT = 10
BLOCK_SCALAR_INDICATORS = {">", ">-", ">+", "|", "|-", "|+"}


class InventoryError(Exception):
    """The plugin or the working directory cannot be inventoried; the message says why."""


class SkillRow(TypedDict):
    """A skill the user can start; `argument_hint` and `description` hold the frontmatter value as parsed."""

    name: str
    command: str
    invocation: str
    argument_hint: object
    description: object


class SkippedName(TypedDict, total=False):
    folder: str
    name: str


class SkippedSkill(SkippedName):
    """A folder without a usable name is listed by `folder`, any other skipped skill by `name`."""

    reason: str


class StageRanking(TypedDict, total=False):
    rank_after: object


class StageEntry(StageRanking):
    """One entry of the shipped stage table, whose fields are checked where they are read."""

    id: object
    artifact_ids: object
    stage: object
    next: object


class WorkflowStage(StageEntry):
    """A stage joined with its catalog artifacts; `context_paths` repeats the protected ones under .context/."""

    produced_by: object
    paths: list[str]
    context_paths: list[str]


class NextStep(TypedDict):
    skill: str
    command: str
    when: object
    installed: bool


class ArtifactPath(TypedDict):
    path: str
    modified: str


class FoundArtifact(TypedDict):
    """`paths` holds the newest matches, and `more_paths` counts the ones left out."""

    id: str
    stage: object
    produced_by: str
    paths: list[ArtifactPath]
    more_paths: int
    next: list[NextStep]


class Inventory(TypedDict):
    schema_version: int
    status: str
    plugin: str
    host: str
    command_prefix: str
    workdir: str
    skills: list[SkillRow]
    skipped: list[SkippedSkill]
    artifacts: list[FoundArtifact]


def emit(payload: Mapping[str, object], code: int) -> int:
    """Print the payload as one line of JSON and return the exit code."""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    return code


def parse_scalar(raw: str) -> object:
    """Read a quoted string, a boolean, or plain text; other YAML types stay text."""
    value = raw.strip()
    if value.startswith('"') and value.endswith('"') and len(value) >= 2:
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if value.startswith("'") and value.endswith("'") and len(value) >= 2:
        return value[1:-1].replace("''", "'")
    if value in ("true", "false"):
        return value == "true"
    return value


def parse_frontmatter(text: str) -> JsonObject | None:
    """Parse the top-level scalar keys of a SKILL.md frontmatter block; return None without one."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration:
        return None

    data: JsonObject = {}
    index = 1
    while index < end:
        line = lines[index]
        index += 1
        if not line.strip() or line.startswith((" ", "\t", "#", "-")) or ":" not in line:
            continue
        key, _, rest = line.partition(":")
        rest = rest.strip()
        if rest in BLOCK_SCALAR_INDICATORS:
            block: list[str] = []
            while index < end and (not lines[index].strip() or lines[index].startswith((" ", "\t"))):
                block.append(lines[index].strip())
                index += 1
            joiner = "\n" if rest.startswith("|") else " "
            data[key.strip()] = joiner.join(part for part in block if part)
            continue
        data[key.strip()] = parse_scalar(rest) if rest else None
    return data


def read_manifest(root: Path) -> tuple[str, str, str]:
    """Return (plugin name, host, command prefix); the converter writes `.codex-plugin` only for Codex."""
    for directory, host, prefix in ((".codex-plugin", "codex", "$"), (".claude-plugin", "claude-code", "/")):
        manifest = root / directory / "plugin.json"
        if manifest.is_file():
            try:
                document: object = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise InventoryError(f"cannot read {manifest}: {error}") from error
            name = object_value(document, str(manifest)).get("name")
            if not isinstance(name, str) or not name:
                raise InventoryError(f"{manifest} has no plugin name")
            return name, host, prefix
    raise InventoryError(f"no .codex-plugin/plugin.json or .claude-plugin/plugin.json under {root}")


def qualified(name: str, plugin: str) -> str:
    """Add the plugin prefix unless the name already carries it, as converted Codex skill names do."""
    return name if name.startswith(f"{plugin}:") else f"{plugin}:{name}"


def load_skills(root: Path, plugin: str, prefix: str) -> tuple[list[SkillRow], list[SkippedSkill]]:
    """The skills the user can start, and every other skill folder with the reason it was skipped."""
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        raise InventoryError(f"no skills directory at {skills_dir}")

    skills: list[SkillRow] = []
    skipped: list[SkippedSkill] = []
    for path in sorted(skills_dir.glob("*/SKILL.md")):
        folder = path.parent.name
        try:
            frontmatter = parse_frontmatter(path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeDecodeError) as error:
            skipped.append({"folder": folder, "reason": f"unreadable: {error}"})
            continue
        raw_name = frontmatter.get("name")
        if not isinstance(raw_name, str):
            skipped.append({"folder": folder, "reason": "no frontmatter name"})
            continue
        name = qualified(raw_name, plugin)
        user_invocable = frontmatter.get("user-invocable")
        if name == qualified(SELF_NAME, plugin):
            skipped.append({"name": name, "reason": "this skill"})
            continue
        # Shipped skills declare user-invocable explicitly; Codex agent skills carry only name and description.
        if user_invocable is None:
            skipped.append({"name": name, "reason": "no user-invocable key (agent, not a skill)"})
            continue
        if user_invocable is not True:
            skipped.append({"name": name, "reason": "background skill the user cannot start"})
            continue
        skills.append(
            {
                "name": name,
                "command": f"{prefix}{name}",
                "invocation": "user" if frontmatter.get("disable-model-invocation") is True else "user, auto",
                "argument_hint": frontmatter.get("argument-hint") or None,
                "description": frontmatter.get("description") or "",
            }
        )
    return skills, skipped


def read_artifact_entries(path: Path) -> list[JsonObject]:
    try:
        table: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InventoryError(f"cannot read {path}: {error}") from error
    entries = as_object(table).get("artifacts")
    if not isinstance(entries, list):
        raise InventoryError(f"{path} has no artifacts list")
    return [object_value(entry, f"{path}: artifacts[]") for entry in entries]


def load_stage_table(plugin_root: Path) -> list[WorkflowStage]:
    """Join each stage with its catalog artifacts, which must exist and share one producer."""
    catalog = read_artifact_entries(plugin_root / CATALOG)
    by_id = {artifact["id"]: artifact for artifact in catalog}
    protected = [
        string_value(artifact["path"], "path").rsplit("/", 1)[-1]
        for artifact in catalog
        if artifact.get("protect_basename")
    ]
    stages: list[WorkflowStage] = []
    for entry in read_artifact_entries(STAGE_TABLE):
        try:
            artifacts = [by_id[artifact_id] for artifact_id in string_list_field(entry, "artifact_ids")]
        except KeyError as error:
            raise InventoryError(f"stage {entry['id']} references an unknown artifact: {error}") from error
        producers = {artifact["producer"] for artifact in artifacts}
        if len(producers) != 1:
            raise InventoryError(f"stage {entry['id']} must reference artifacts with one producer")
        paths = [string_value(artifact["path"], "path") for artifact in artifacts]
        context_paths = [
            f".context/{path}"
            for path in paths
            if "/" not in path and any(path == pattern or fnmatchcase(path, pattern) for pattern in protected)
        ]
        stage = cast(StageEntry, entry)
        stages.append({**stage, "produced_by": producers.pop(), "paths": paths, "context_paths": context_paths})
    return stages


def modified(path: Path) -> str:
    stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return stamp.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def match_pattern(workdir: Path, pattern: str) -> list[Path]:
    """Existing paths for a catalog pattern; a trailing slash matches directories only, anything else files only."""
    want_dir = pattern.endswith("/")
    clean = pattern.rstrip("/")
    candidates = sorted(workdir.glob(clean)) if any(char in clean for char in "*?[") else [workdir / clean]
    return [candidate for candidate in candidates if (candidate.is_dir() if want_dir else candidate.is_file())]


def rank_after_anchors(found: list[FoundArtifact], rank_after: dict[str, list[str]]) -> list[FoundArtifact]:
    """Move each artifact whose `rank_after` entry also matched to just after the last of those entries."""
    present = {artifact["id"] for artifact in found}
    deferred = [artifact for artifact in found if present.intersection(rank_after.get(artifact["id"], []))]
    ordered = [artifact for artifact in found if artifact not in deferred]
    for artifact in deferred:
        anchors = rank_after[artifact["id"]]
        position = max(index for index, other in enumerate(ordered) if other["id"] in anchors)
        ordered.insert(position + 1, artifact)
    return ordered


def find_artifacts(
    workdir: Path, plugin: str, prefix: str, installed: set[str], stages: list[WorkflowStage]
) -> list[FoundArtifact]:
    """The stages with a matching path, newest first, except where a stage's `rank_after` places it later."""
    found: list[tuple[str, FoundArtifact]] = []
    rank_after: dict[str, list[str]] = {}
    for entry in stages:
        artifact_id = string_value(entry["id"], "id")
        rank_after[artifact_id] = string_list_field(dict(entry), "rank_after")
        matches: list[Path] = []
        for pattern in entry["paths"] + entry["context_paths"]:
            for match in match_pattern(workdir, pattern):
                if match not in matches:
                    matches.append(match)
        if not matches:
            continue
        matches.sort(key=lambda match: match.stat().st_mtime, reverse=True)
        next_steps: list[NextStep] = []
        for step in object_list_value(entry["next"], "next"):
            name = qualified(string_value(step["skill"], "skill"), plugin)
            next_steps.append(
                {
                    "skill": name,
                    "command": f"{prefix}{name}" + (f" {step['args']}" if step.get("args") else ""),
                    "when": step["when"],
                    "installed": name in installed,
                }
            )
        paths: list[ArtifactPath] = [
            {"path": match.relative_to(workdir).as_posix(), "modified": modified(match)}
            for match in matches[:MAX_PATHS_PER_ARTIFACT]
        ]
        artifact: FoundArtifact = {
            "id": artifact_id,
            "stage": entry["stage"],
            "produced_by": qualified(string_value(entry["produced_by"], "produced_by"), plugin),
            "paths": paths,
            "more_paths": max(0, len(matches) - MAX_PATHS_PER_ARTIFACT),
            "next": next_steps,
        }
        found.append((paths[0]["modified"], artifact))
    found.sort(key=lambda item: item[0], reverse=True)
    return rank_after_anchors([artifact for _, artifact in found], rank_after)


def build(plugin_root: Path, workdir: Path) -> Inventory:
    if not workdir.is_dir():
        raise InventoryError(f"working directory {workdir} does not exist")
    plugin, host, prefix = read_manifest(plugin_root)
    skills, skipped = load_skills(plugin_root, plugin, prefix)
    installed = {skill["name"] for skill in skills}
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ok",
        "plugin": plugin,
        "host": host,
        "command_prefix": prefix,
        "workdir": str(workdir),
        "skills": skills,
        "skipped": skipped,
        "artifacts": find_artifacts(workdir, plugin, prefix, installed, load_stage_table(plugin_root)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only skill and artifact inventory for suggest-next.")
    parser.add_argument("--plugin-root", required=True, help="installed plugin root that holds skills/")
    parser.add_argument("--workdir", default=".", help="directory to check for workflow artifacts")
    args = parser.parse_args(argv)
    try:
        payload = build(Path(args.plugin_root).resolve(), Path(args.workdir).resolve())
    except (InventoryError, OSError) as error:
        return emit({"schema_version": SCHEMA_VERSION, "status": "error", "message": str(error)}, 2)
    except Exception as error:  # Fail closed with one JSON document instead of a traceback.
        message = f"unexpected helper failure: {error!r}"
        return emit({"schema_version": SCHEMA_VERSION, "status": "error", "message": message}, 2)
    return emit(payload, 0)


if __name__ == "__main__":
    sys.exit(main())
