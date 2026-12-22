#!/usr/bin/env python3
"""Stage, validate, and prepare screenshot and video evidence for a Pull Request.

Evidence lives in one run directory below ``<repo>/.trackbed/pr-evidence/``, which
Git's local exclude file hides so no workflow commits it. ``gh pr create --attach``
uploads the files; this helper never uploads anything.

Subcommands:

- ``init`` creates a run directory and an empty manifest.
- ``discover`` lists recent workspace media candidates for review.
- ``add`` validates one image or video, copies it into the run directory, and
  records it. ``--spec 'path#alt'`` mirrors the ``gh --attach`` syntax.
- ``show`` prints the revalidated manifest.
- ``prepare`` revalidates every entry against a final PR body and writes the body
  to publish, an evidence-free fallback body, and NUL-delimited ``--attach``
  values.
- ``strip`` removes every evidence reference from a body, for publishing
  without attachments when the manifest cannot be used.

Every subcommand prints one JSON document on success and exits 1 with a
one-line diagnostic on failure.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypedDict, cast

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from pr_staging import (  # noqa: E402
    StagedRun,
    StagingError,
    fail_if_symlink_chain,
    load_manifest,
    locked_run,
    manifest_location,
    open_run,
    reject_uncommitted_repo_file,
    relative_to_directory,
    resolve_repo_root,
    sha256,
    slugify,
    source_path,
    split_source,
    staged_file,
    write_manifest,
)

SCHEMA_VERSION = 1
EVIDENCE_DIR = Path(".trackbed") / "pr-evidence"
DISCOVERY_DIRS = (".context/", ".trackbed/copy-review/", EVIDENCE_DIR.as_posix() + "/")
MAX_CANDIDATES = 20
MAX_ATTACHMENTS = 50
IMAGE_LIMIT = 10 * 1024 * 1024
VIDEO_LIMIT = 100 * 1024 * 1024
IMAGE_EXTENSIONS = {".gif", ".jpeg", ".jpg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mov", ".mp4", ".webm"}
ROLES = ("before", "after", "other")
SOURCES = ("user", "capture", "reuse")
MAX_ALT_LENGTH = 200
# A path to a run directory or file inside the evidence directory. A mention of the
# directory itself, such as `.trackbed/pr-evidence/` or `.trackbed/pr-evidence/<run-id>/`,
# names no local file and stays in the body.
LEFTOVER_PATH_PATTERN = re.compile(r"\.trackbed/pr-evidence/[\w.-]*\w")
FILE_NAME_PATTERN = re.compile(r"[0-9]{2}-(before|after|other)-[a-z0-9-]{1,40}\.[a-z0-9]{3,4}")
# Markdown image or link targets and HTML src attributes that point into the evidence directory.
REFERENCE_PATTERN = re.compile(
    r"(?P<image>!?)\[(?P<alt>[^\]\n]*)\]\((?P<md>\./\.trackbed/pr-evidence/[^)\s]+)\)"
    r"|<img\b[^>]*?\bsrc=\"(?P<html>\./\.trackbed/pr-evidence/[^\"]+)\"[^>]*>"
)


class MediaCandidate(TypedDict):
    file: str
    kind: str


class EvidenceEntry(MediaCandidate):
    """One staged image or video. `ref` is the image target `gh pr create --attach` rewrites."""

    alt: str
    ref: str
    role: str
    sha256: str
    source: str


class StagedEvidence(TypedDict):
    dir: str
    entries: list[EvidenceEntry]
    manifest: str


class PreparedEvidence(TypedDict):
    attachments: int
    body_file: str
    fallback_body_file: str
    attach_file: str
    referenced_in_body: list[str]
    appended_by_gh: list[str]
    stripped_references: list[str]
    dropped_lines: int
    roles: dict[str, int]


class StrippedBody(TypedDict):
    body_file: str
    dropped_lines: int
    stripped_references: int


def clean_alt(value: str) -> str:
    text = " ".join(value.split())
    if not text:
        raise StagingError("alt text must not be empty")
    if len(text) > MAX_ALT_LENGTH:
        raise StagingError(f"alt text must be at most {MAX_ALT_LENGTH} characters")
    if any(character in text for character in "[]()<>#`|"):
        raise StagingError("alt text must not contain [ ] ( ) < > # ` or |")
    return text


def media_kind(path: Path) -> tuple[str, int]:
    extension = path.suffix.lower()
    if extension in IMAGE_EXTENSIONS:
        return "image", IMAGE_LIMIT
    if extension in VIDEO_EXTENSIONS:
        return "video", VIDEO_LIMIT
    supported = ", ".join(sorted(IMAGE_EXTENSIONS | VIDEO_EXTENSIONS))
    raise StagingError(f"{path.name} has an unsupported file type; use one of {supported}")


def matches_signature(path: Path) -> bool:
    with path.open("rb") as handle:
        head = handle.read(16)
    extension = path.suffix.lower()
    if extension == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {".jpg", ".jpeg"}:
        return head.startswith(b"\xff\xd8\xff")
    if extension == ".gif":
        return head[:6] in {b"GIF87a", b"GIF89a"}
    if extension == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if extension in {".mp4", ".mov"}:
        return head[4:8] in {b"ftyp", b"moov", b"wide", b"mdat", b"free"}
    if extension == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return False


def check_media_file(path: Path) -> tuple[str, int]:
    if path.is_symlink() or not path.is_file():
        raise StagingError(f"{path} must be a regular file, not a symlink")
    kind, limit = media_kind(path)
    size = path.stat().st_size
    if size == 0:
        raise StagingError(f"{path.name} is empty")
    if size > limit:
        raise StagingError(f"{path.name} exceeds the {limit // (1024 * 1024)} MB {kind} limit")
    if not matches_signature(path):
        raise StagingError(f"{path.name} content does not match its {path.suffix.lower()} extension")
    return kind, size


def infer_role(name: str, alt: str) -> str:
    for text in (alt.lower(), name.lower()):
        for role in ("before", "after"):
            if re.match(rf"^{role}\b|^{role}[-_]", text):
                return role
    return "other"


def reference_for(run_id: str, file_name: str) -> str:
    return f"./{EVIDENCE_DIR.as_posix()}/{run_id}/{file_name}"


def command_init(args: argparse.Namespace) -> StagedRun:
    return open_run(resolve_repo_root(args.repo_root), EVIDENCE_DIR, SCHEMA_VERSION)


def command_discover(args: argparse.Namespace) -> dict[str, list[MediaCandidate]]:
    repo_root = resolve_repo_root(args.repo_root)
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repo_root),
            "ls-files",
            "--others",
            "--ignored",
            "--exclude-standard",
            "-z",
            "--",
            *DISCOVERY_DIRS,
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise StagingError("could not list Git-ignored workspace media")

    candidates: list[tuple[int, Path, str]] = []
    for name in result.stdout.split(b"\0"):
        path = repo_root / os.fsdecode(name)
        if path.suffix.lower() not in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS:
            continue
        try:
            fail_if_symlink_chain(path, repo_root)
            kind, _ = check_media_file(path)
            candidates.append((path.stat().st_mtime_ns, path, kind))
        except (StagingError, OSError):
            continue

    candidates.sort(reverse=True)
    return {
        "candidates": [{"file": str(path), "kind": kind} for _, path, kind in candidates[:MAX_CANDIDATES]],
    }


def command_add(args: argparse.Namespace, repo_root: Path, manifest: Path) -> EvidenceEntry:
    payload = load_manifest(manifest, SCHEMA_VERSION)
    entries = cast("list[EvidenceEntry]", payload["entries"])
    if len(entries) >= MAX_ATTACHMENTS:
        raise StagingError(f"gh attaches at most {MAX_ATTACHMENTS} files per Pull Request")

    if args.spec is not None and args.file is not None:
        raise StagingError("pass either --spec or --file, not both")
    if args.spec is None and args.file is None:
        raise StagingError("pass --spec or --file")
    path_text, alt_text = split_source(args.spec, args.file, args.alt)
    source = source_path(path_text)
    if args.source == "reuse":
        # Classify each link by its own directory before any later parent segments.
        for component in (source, *source.parents):
            if not component.is_symlink():
                continue
            link = component.parent.resolve() / component.name
            if relative_to_directory(link, repo_root) is not None:
                raise StagingError(f"{component} must not be a symlink")
        reject_uncommitted_repo_file(repo_root, source, tracked_policy="reject")
    kind, _size = check_media_file(source)
    if args.source == "user":
        reject_uncommitted_repo_file(repo_root, source)

    alt = clean_alt(alt_text or source.stem.replace("-", " ").replace("_", " "))
    role = args.role if args.role != "auto" else infer_role(source.name, alt)
    run_id = manifest.parent.name
    file_name = f"{len(entries) + 1:02d}-{role}-{slugify(alt, 'evidence')}{source.suffix.lower()}"
    destination = manifest.parent / file_name
    if destination.exists():
        raise StagingError(f"{file_name} already exists in the run directory")
    digest = sha256(source)
    if any(entry.get("sha256") == digest for entry in entries):
        raise StagingError(f"{source.name} is already staged")

    entry: EvidenceEntry = {
        "alt": alt,
        "file": file_name,
        "kind": kind,
        "ref": reference_for(run_id, file_name),
        "role": role,
        "sha256": digest,
        "source": args.source,
    }
    entries.append(entry)
    try:
        shutil.copyfile(source, destination)
        if sha256(destination) != digest:
            raise StagingError(f"{source.name} changed while it was copied")
        write_manifest(manifest, payload)
    except (StagingError, OSError):
        destination.unlink(missing_ok=True)
        raise
    return entry


def validated_entries(repo_root: Path, manifest: Path) -> list[EvidenceEntry]:
    """Recheck every staged file and manifest field, and return the entries with normalized alt text."""
    payload = load_manifest(manifest, SCHEMA_VERSION)
    run_id = manifest.parent.name
    entries: list[EvidenceEntry] = []
    for index, raw in enumerate(cast("list[EvidenceEntry]", payload["entries"])):
        path = staged_file(repo_root, manifest, raw, index, FILE_NAME_PATTERN)
        kind, _size = check_media_file(path)
        if raw.get("kind") != kind or raw.get("role") not in ROLES or raw.get("source") not in SOURCES:
            raise StagingError(f"entries[{index}] has an invalid kind, role, or source")
        if raw.get("sha256") != sha256(path):
            raise StagingError(f"{path.name} changed after it was staged")
        if raw.get("ref") != reference_for(run_id, path.name):
            raise StagingError(f"entries[{index}].ref does not match its file")
        entries.append({**raw, "alt": clean_alt(str(raw.get("alt", "")))})
    if len(entries) > MAX_ATTACHMENTS:
        raise StagingError(f"gh attaches at most {MAX_ATTACHMENTS} files per Pull Request")
    return entries


def command_show(_args: argparse.Namespace, repo_root: Path, manifest: Path) -> StagedEvidence:
    entries = validated_entries(repo_root, manifest)
    return {"dir": str(manifest.parent), "entries": entries, "manifest": str(manifest)}


def drop_leftover_lines(body: str, keep: set[str]) -> tuple[str, int]:
    """Drop any line that still names a path inside the evidence directory outside a kept reference."""
    kept_lines = []
    dropped = 0
    for line in body.splitlines(keepends=True):
        masked = line
        for reference in keep:
            masked = masked.replace(reference, "")
        if LEFTOVER_PATH_PATTERN.search(masked):
            dropped += 1
            continue
        kept_lines.append(line)
    return "".join(kept_lines), dropped


def strip_reference(match: re.Match[str]) -> str:
    alt = match.group("alt")
    if alt is None:
        return ""
    return f"_{alt}_" if alt.strip() else ""


def command_prepare(args: argparse.Namespace, repo_root: Path, manifest: Path) -> PreparedEvidence:
    entries = validated_entries(repo_root, manifest)
    body_path = Path(args.body_file)
    out_dir = Path(args.out_dir)
    if not out_dir.is_dir() or out_dir.is_symlink():
        raise StagingError("--out-dir must be an existing directory")
    body = body_path.read_text(encoding="utf-8")

    attachable = {entry["ref"]: entry for entry in entries}
    referenced: set[str] = set()
    kept_references: set[str] = set()
    unknown: list[str] = []

    def keep_or_strip(match: re.Match[str]) -> str:
        # Keep only the canonical ![alt](ref) form for a staged image; gh rewrites that form.
        target = match.group("md")
        entry = attachable.get(target) if target else None
        if match.group("image") and entry is not None and entry["kind"] == "image":
            referenced.add(target)
            kept_references.add(match.group(0))
            return match.group(0)
        unknown.append(target or match.group("html"))
        return strip_reference(match)

    publish_body, dropped = drop_leftover_lines(REFERENCE_PATTERN.sub(keep_or_strip, body), kept_references)
    fallback_body, _ = drop_leftover_lines(REFERENCE_PATTERN.sub(strip_reference, body), set())

    attach_values = []
    for entry in entries:
        value = entry["ref"]
        if entry["kind"] == "image":
            value = f"{value}#{entry['alt']}"
        attach_values.append(value)

    (out_dir / "body.md").write_text(publish_body, encoding="utf-8")
    (out_dir / "fallback-body.md").write_text(fallback_body, encoding="utf-8")
    (out_dir / "attach.nul").write_bytes(b"".join(value.encode("utf-8") + b"\0" for value in attach_values))
    return {
        "attachments": len(attach_values),
        "body_file": str(out_dir / "body.md"),
        "fallback_body_file": str(out_dir / "fallback-body.md"),
        "attach_file": str(out_dir / "attach.nul"),
        "referenced_in_body": sorted(referenced),
        "appended_by_gh": [entry["ref"] for entry in entries if entry["ref"] not in referenced],
        "stripped_references": unknown,
        "dropped_lines": dropped,
        "roles": {role: sum(1 for entry in entries if entry["role"] == role) for role in ROLES},
    }


def command_strip(args: argparse.Namespace) -> StrippedBody:
    body = Path(args.body_file).read_text(encoding="utf-8")
    stripped = REFERENCE_PATTERN.findall(body)
    out_file = Path(args.out_file)
    if out_file.is_symlink():
        raise StagingError("--out-file must not be a symlink")
    result, dropped = drop_leftover_lines(REFERENCE_PATTERN.sub(strip_reference, body), set())
    out_file.write_text(result, encoding="utf-8")
    return {"body_file": str(out_file), "dropped_lines": dropped, "stripped_references": len(stripped)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="create a run directory and manifest")
    init.add_argument("--repo-root", required=True)

    discover = subparsers.add_parser("discover", help="list ignored workspace images and videos for inspection")
    discover.add_argument("--repo-root", required=True)

    add = subparsers.add_parser("add", help="validate, copy, and record one image or video")
    add.add_argument("--repo-root", required=True)
    add.add_argument("--manifest", required=True)
    add.add_argument("--spec", help="'path#alt text', the gh --attach syntax")
    add.add_argument("--file", help="path to the image or video")
    add.add_argument("--alt", help="alt text when using --file")
    add.add_argument("--role", choices=(*ROLES, "auto"), default="auto")
    add.add_argument("--source", choices=SOURCES, required=True)

    show = subparsers.add_parser("show", help="print the revalidated manifest")
    show.add_argument("--repo-root", required=True)
    show.add_argument("--manifest", required=True)

    prepare = subparsers.add_parser("prepare", help="write the publish body, fallback body, and attach values")
    prepare.add_argument("--repo-root", required=True)
    prepare.add_argument("--manifest", required=True)
    prepare.add_argument("--body-file", required=True)
    prepare.add_argument("--out-dir", required=True)

    strip = subparsers.add_parser("strip", help="remove every evidence reference from a body")
    strip.add_argument("--body-file", required=True)
    strip.add_argument("--out-file", required=True)
    return parser


COMMANDS: dict[str, Callable[[argparse.Namespace], Mapping[str, object]]] = {
    "init": command_init,
    "discover": command_discover,
    "strip": command_strip,
}
MANIFEST_COMMANDS: dict[str, Callable[[argparse.Namespace, Path, Path], Mapping[str, object]]] = {
    "add": command_add,
    "show": command_show,
    "prepare": command_prepare,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: Mapping[str, object]
    try:
        if args.command in COMMANDS:
            result = COMMANDS[args.command](args)
        else:
            repo_root = resolve_repo_root(args.repo_root)
            manifest = manifest_location(repo_root, EVIDENCE_DIR, args.manifest)
            with locked_run(manifest, "evidence"):
                result = MANIFEST_COMMANDS[args.command](args, repo_root, manifest)
    except (StagingError, OSError, UnicodeError, subprocess.SubprocessError) as exc:
        print(f"pr-evidence {args.command} failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
