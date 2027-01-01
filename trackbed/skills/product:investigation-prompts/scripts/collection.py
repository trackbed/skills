"""Render one private draft into standalone prompts and check exact exports."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from string import Template
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PHASES = ("Orientation", "Investigation", "Counterexamples", "Synthesis", "Presentation and verification")
COMMON = "question context permissions baseline changes"
# How each host spells the skill that holds a session to its time budget. Claude Code does not
# expand the colon form in a message sent from another chat.
SUSTAIN = {
    "claude": "/trackbed:workflow-sustain-work",
    "codex": "$trackbed:workflow:sustain-work",
    "none": None,
}
DETAIL = "title role priority decision scope sources fallback method challenge acceptance limits demo followup"


def positive(value: object) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"expected a positive integer, got {value!r}")
    return value


def fields(record: dict[str, object], names: str) -> dict[str, str]:
    result = {}
    for key in names.split():
        value = record[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing text for {key}")
        result[key] = value.strip()
    return result


def read_draft(path: Path) -> dict[str, object]:
    if path.is_symlink() or not path.is_file() or not re.fullmatch(r"[a-z][a-z0-9-]*-r[1-9][0-9]*\.json", path.name):
        raise ValueError("use a regular draft named like pickup-r1.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a collection object")
    return data


def identities(data: dict[str, object]) -> tuple[set[int], set[int]]:
    prompts, retired = data["prompts"], data["retired"]
    if not isinstance(prompts, list) or not prompts or not isinstance(retired, list):
        raise ValueError("expected a nonempty prompts list and a retired list")
    active = {positive(item["id"]) for item in prompts}
    inactive = {positive(item) for item in retired}
    if len(active | inactive) != len(prompts) + len(retired):
        raise ValueError("duplicate or retired ID")
    return active, inactive


def opening(data: dict[str, object], minutes: int) -> str:
    """Return the first lines of a prompt: the command that sustains it, or nothing for other hosts."""
    agent = data.get("agent", "none")
    if not isinstance(agent, str) or agent not in SUSTAIN:
        raise ValueError("agent must be claude, codex or none")
    command = SUSTAIN[agent]
    if command is None:
        return ""
    if not 10 <= minutes <= 1440:
        raise ValueError("a sustained prompt needs 10 to 1440 minutes")
    hours, rest = divmod(minutes, 60)
    return f"{command} {f'{hours}h' if hours else ''}{f'{rest}m' if rest else ''}\n\n"


def render(path: Path, previous: Path | None, count: int | None, deep: bool) -> dict[str, bytes]:
    """Return Markdown by filename, rejecting incomplete prompts, invalid ID history and budget drift."""
    data = read_draft(path)
    active, retired = identities(data)
    if count is not None and count != len(active):
        raise ValueError("prompt count mismatch")
    if previous:
        old, gone = identities(read_draft(previous))
        if retired != gone | (old - active) or any(i <= max(old | gone) for i in active - old):
            raise ValueError("preserve retired IDs and allocate new IDs above the previous maximum")

    common = fields(data, COMMON)
    template = Template((ROOT / "assets/prompt.md").read_text(encoding="utf-8"))
    files = {}
    rows = []
    demos: set[str] = set()
    total = 0
    current = 0
    prompts = data["prompts"]
    assert isinstance(prompts, list)
    for rank, item in enumerate(prompts, 1):
        detail = fields(item, DETAIL)
        number = f"{item['id']:03d}"
        name = f"{number}.md"
        wave = positive(item["round"])
        if wave < current or wave > current + 1:
            raise ValueError("order prompts by consecutive rounds starting at 1")
        current = wave
        minutes = positive(item["minutes"])
        phases = item["phases"]
        if (
            not isinstance(phases, list)
            or len(phases) != len(PHASES)
            or sum(positive(m) for m in phases) != minutes
            or (deep and minutes != 720)
        ):
            raise ValueError(f"{number}: check five phase budgets and total minutes")
        total += minutes
        plan = "\n".join(f"- {label} — {m} min" for label, m in zip(PHASES, phases))
        demo = " ".join(detail["demo"].casefold().split())
        if demo in demos:
            raise ValueError(f"{number}: tailor each demo to its decision")
        demos.add(demo)
        title = detail["title"]
        if any(c in title for c in "[]\r\n\\"):
            raise ValueError("use plain single-line titles")
        body = template.substitute(**common, **detail, collection=path.stem, number=number, minutes=minutes, plan=plan)
        files[name] = (opening(data, minutes) + body).encode()
        rows.append(
            f"{rank}. Round {wave} · [{number} — {title}]({name}) · {minutes} min — "
            f"{detail['decision']} {detail['priority']}"
        )

    procedure = (ROOT / "references/coordination.md").read_text(encoding="utf-8")
    heading = "## Reconcile a batch"
    catalogue = [
        f"# {path.stem} — {common['question']}",
        f"Internal only. {len(active)} prompts · {total} minutes · "
        f"{total / 60:.2f} planned agent-hours. Nothing launched.",
        common["permissions"],
        "Send each file as the first message of its own session. "
        + (
            "Its first line starts the trackbed skill that keeps the session working for the planned time."
            if opening(data, 60)
            else "Nothing in these files keeps a session working for the planned time."
        ),
        common["changes"],
        "Retired IDs — " + (", ".join(f"{i:03d}" for i in sorted(retired)) or "none"),
        "## Recommended order",
        "\n".join(rows),
        procedure[procedure.index(heading) :],
    ]
    files[f"{path.stem}.md"] = "\n\n".join(catalogue).encode()
    return files


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def build(draft: Path, files: dict[str, bytes]) -> None:
    folder, record = draft.with_suffix(""), draft.with_suffix(".record.json")
    if record.is_symlink() or record.exists():
        raise ValueError(f"build record already exists: {record.name}")
    folder.mkdir(mode=0o700)
    for name, content in files.items():
        (folder / name).write_bytes(content)
    saved = {"draft": digest(draft.read_bytes()), "files": {name: digest(content) for name, content in files.items()}}
    record.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")


def verify(draft: Path) -> dict[str, bytes]:
    """Return the saved Markdown after checking it against the build record.

    Comparing with a new render would reject unchanged collections after a plugin update rewords the template.
    """
    folder, record = draft.with_suffix(""), draft.with_suffix(".record.json")
    if record.is_symlink() or not record.is_file():
        raise ValueError(f"missing or unsafe build record: {record.name}")
    saved = json.loads(record.read_text(encoding="utf-8"))
    if not isinstance(saved, dict) or not isinstance(saved.get("files"), dict):
        raise ValueError(f"invalid build record: {record.name}")
    if saved.get("draft") != digest(draft.read_bytes()):
        raise ValueError("draft changed since this revision was built")
    expected = saved["files"]
    if folder.is_symlink() or {p.name for p in folder.iterdir()} != expected.keys():
        raise ValueError("unexpected directory or file list")
    files = {}
    for name in expected:
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"unsafe file: {name}")
        files[name] = path.read_bytes()
        if digest(files[name]) != expected[name]:
            raise ValueError(f"file changed since this revision was built: {name}")
    return files


def deliver(draft: Path, files: dict[str, bytes], check: bool, archive: bool) -> None:
    if not check:
        build(draft, files)
    files = verify(draft)
    if archive:
        target = draft.with_suffix(".zip")
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError("unsafe archive destination")
        if not target.exists():
            with ZipFile(target, "x") as output:
                for name, content in files.items():
                    output.writestr(name, content)
        with ZipFile(target) as saved:
            if saved.namelist() != list(files) or any(saved.read(k) != v for k, v in files.items()):
                raise ValueError("archive differs from Markdown")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--count", type=int)
    parser.add_argument("--deep", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    try:
        # Only new builds need the choice, so deep collections from before it still pass --check.
        if args.deep and not args.check and "agent" not in read_draft(args.draft):
            raise ValueError("a deep collection needs an agent: claude, codex or none")
        files = render(args.draft, args.previous, args.count, args.deep)
        deliver(args.draft, files, args.check, args.zip)
        folder = args.draft.with_suffix("")
        print(f"Verified {len(files) - 1} prompts and catalogue in {folder}" + (" and ZIP" if args.zip else ""))
    except (OSError, KeyError, TypeError, ValueError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
