#!/usr/bin/env python3
"""Turn a normalized Linear snapshot into a ranked, offline dependency map."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
ASSETS = Path(__file__).resolve().parents[1] / "assets"
sys.path.insert(0, str(ROOT / "scripts/lib"))

from inline_page import (  # noqa: E402
    csp_meta,
    fill_template,
    json_script,
    read_inline_asset,
    write_page,
)

OWNER_GRADE = "agent-ready-with-owner-review"
READY_GRADES = ("agent-ready", OWNER_GRADE)


@dataclass
class Issue:
    id: str
    title: str
    state: str
    status: str
    owner: str
    url: str
    grade: str
    evidence: str
    checks: str
    owner_line: str
    review_revision: str
    blocks: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    context: dict[str, list[str]] = field(default_factory=dict)
    reach: int = 0
    cycle: bool = False
    start: str = "n/a"
    lane: str = "waiting"
    frees: list[str] = field(default_factory=list)
    frees_manual: list[str] = field(default_factory=list)

    def link(self, label: str, key: str) -> None:
        keys = self.context.setdefault(label, [])
        if key not in keys:
            keys.append(key)

    @property
    def new_work(self) -> bool:
        return self.grade in READY_GRADES and self.state in ("backlog", "unstarted")


def text(value: object, name: str, choices: tuple[str, ...] = ()) -> str:
    if not isinstance(value, str) or not value.strip() or (choices and value not in choices):
        raise ValueError(f"Invalid {name}, expected {', '.join(choices) or 'nonempty text'}")
    return value.strip()


def identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9_]+-[0-9]+", value):
        raise ValueError(f"Invalid issue identifier {value!r}")
    return value


def owner_review(row: dict[str, object], key: str, grade: str) -> tuple[str, str]:
    if grade != OWNER_GRADE:
        if "ownerReview" in row:
            raise ValueError(f"{key} ownerReview requires grade {OWNER_GRADE}")
        return "", ""
    review = row.get("ownerReview")
    fields = ("role", "decision", "evidence", "pause", "revision")
    if not isinstance(review, dict) or review.keys() != set(fields):
        raise ValueError(f"{key} ownerReview requires exactly {', '.join(fields)}")
    role, decision, evidence, pause, revision = (text(review[k], f"{key} ownerReview.{k}") for k in fields)
    line = f"Owner review ({key}): {role} must {decision} after reviewing {evidence}. Pause before {pause}."
    return line, revision


def read_issue(row: dict[str, object]) -> Issue:
    key = identifier(row.get("id"))
    # A misspelled relation field would silently turn a blocked issue into a starting point.
    fields = {"id", "title", "state", "status", "owner", "url", "grade", "evidence", "checks"}
    extra = row.keys() - fields - {"blocks", "blockedBy", "ownerReview", *CONTEXT}
    if extra:
        raise ValueError(f"{key} has unexpected fields: {', '.join(sorted(extra))}")
    state = text(row.get("state"), f"{key} state", ("triage", "backlog", "unstarted", "started"))
    grade = text(row.get("grade"), f"{key} grade", (*READY_GRADES, "needs-refinement", "human-only"))
    line, revision = owner_review(row, key, grade)
    url = row.get("url", "")
    if not isinstance(url, str) or (url and not re.fullmatch(r"https://linear\.app/[^\s?#]+", url)):
        raise ValueError(f"{key} requires a Linear HTTPS URL or no url field")
    return Issue(
        key,
        text(row.get("title"), f"{key} title"),
        state,
        text(row.get("status", state), f"{key} status"),
        text(row.get("owner", "Owner unknown"), f"{key} owner"),
        url,
        grade,
        text(row.get("evidence"), f"{key} evidence"),
        text(row.get("checks"), f"{key} checks", ("verified", "waiting", "unknown")),
        line,
        revision,
    )


# Each pair describes the link as seen from the reporting issue and the other endpoint.
CONTEXT = {
    "parent": ("Parent", "Children"),
    "children": ("Children", "Parent"),
    "related": ("Related", "Related"),
    "duplicates": ("Duplicates", "Duplicates"),
}


def relations(row: dict[str, object]) -> set[tuple[str, str]]:
    links: set[tuple[str, str]] = set()
    for name in ("blocks", "blockedBy", *CONTEXT):
        if name not in row:
            continue
        values = [row[name]] if name == "parent" else row[name]
        if not isinstance(values, list):
            raise ValueError(f"{row['id']} {name} must be an array")
        links.update((name, identifier(other)) for other in values)
    return links


def connect(issues: dict[str, Issue], edges: set[tuple[str, str]], outside: dict[str, str], gaps: list[str]) -> None:
    for source, target in sorted(edges):
        if source == target:
            issues[source].cycle = True
            issues[source].blockers.append(source)
            continue
        if source in issues and target in issues:
            issues[source].blocks.append(target)
            issues[target].blockers.append(source)
            continue
        incoming = target in issues
        key, other = (target, source) if incoming else (source, target)
        state = outside.get(other, "unknown")
        if state == "unknown":
            gaps.append(f"{key} has an unverified dependency link to {other}.")
        label = "Blocked by" if incoming else "Blocks"
        issues[key].link(f"{label} · {state} outside map", other)
        if incoming and state == "open":
            issues[key].blockers.append(other)


def measure(issues: dict[str, Issue], partial: bool) -> list[Issue]:
    for issue in issues.values():
        # Count the union of paths. Reaching the origin again proves a cycle through this issue.
        reached: set[str] = set()
        pending = issue.blocks.copy()
        while pending:
            key = pending.pop()
            if key not in reached:
                reached.add(key)
                pending.extend(issues[key].blocks)
        issue.cycle = issue.cycle or issue.id in reached
        reached.discard(issue.id)
        issue.reach = len(reached)
        if issue.grade not in READY_GRADES:
            continue
        if issue.blockers or issue.checks == "waiting":
            issue.start = "awaiting-prerequisite"
        elif partial or issue.checks == "unknown":
            issue.start = "unknown"
        else:
            issue.start = "ready-to-start"
            if issue.new_work:
                issue.lane = "manual" if issue.grade == OWNER_GRADE else "autonomous"

    for issue in issues.values():
        if partial or issue.cycle:
            continue
        for key in issue.blocks:
            child = issues[key]
            if child.new_work and child.checks == "verified" and child.blockers == [issue.id]:
                freed = issue.frees_manual if child.grade == OWNER_GRADE else issue.frees
                freed.append(key)
    return sorted(issues.values(), key=lambda i: (-i.reach, -len(i.blocks), -len(i.frees), i.id))


def analyze(data: object) -> tuple[str, list[str], list[Issue]]:
    if not isinstance(data, dict):
        raise ValueError("Expected a snapshot object")
    if data.keys() - {"team", "gaps", "outside", "issues"}:
        raise ValueError("Use only team, gaps, outside and issues in the snapshot")
    team = text(data.get("team"), "team")
    if not isinstance(data.get("gaps"), list):
        raise ValueError("Provide a gaps array, empty for complete coverage")
    gaps = [text(gap, "gap") for gap in data["gaps"]]
    raw_outside = data.get("outside", {})
    if not isinstance(raw_outside, dict):
        raise ValueError("Expected an outside status map")
    outside = {identifier(k): text(v, k, ("open", "closed", "unknown")) for k, v in raw_outside.items()}
    rows = data.get("issues")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected at least one open team issue")
    issues: dict[str, Issue] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected an issue object")
        issue = read_issue(row)
        if issue.id in issues or issue.id in outside:
            raise ValueError(f"Duplicate issue {issue.id}")
        issues[issue.id] = issue

    edges: set[tuple[str, str]] = set()
    for row in rows:
        issue = issues[row["id"]]
        for name, other in sorted(relations(row)):
            if name == "blocks":
                edges.add((issue.id, other))
            elif name == "blockedBy":
                edges.add((other, issue.id))
            else:
                label, reverse = CONTEXT[name]
                issue.link(label, other)
                if other in issues:
                    issues[other].link(reverse, issue.id)
    connect(issues, edges, outside, gaps)
    return team, gaps, measure(issues, bool(gaps))


def build(data: object) -> dict[str, object]:
    team, gaps, ranked = analyze(data)
    blockers = [issue for issue in ranked if issue.blocks]
    candidates = [i for i in blockers if i.lane == "autonomous"]
    # Prefer work nobody holds. An unconfirmed owner counts as assigned.
    first = max(candidates, key=lambda i: (i.owner == "Unassigned", len(i.frees)), default=None)
    now = datetime.now(timezone.utc)
    summary = {
        "team": team,
        "time": now.strftime("%Y-%m-%d %H:%M UTC"),
        "gaps": gaps,
        "open": len(ranked),
        "blocking": len(blockers),
        "cycles": [i.id for i in ranked if i.cycle],
        "startable": [i.id for i in candidates],
        "manual": [i.id for i in blockers if i.lane == "manual"],
        "first": first.id if first else None,
        "owner": first.owner if first else None,
        "frees": first.frees if first else [],
        "frees_manual": first.frees_manual if first else [],
    }
    model = {**summary, "issues": [asdict(issue) for issue in ranked]}
    script = read_inline_asset(ASSETS / "map.js", "</script")
    tokens = read_inline_asset(ROOT / "shared/visual/assets/report-tokens.css", "</style")
    page = fill_template(
        (ASSETS / "map.html").read_text(encoding="utf-8"),
        {
            "{{policy}}": csp_meta(script),
            "{{style}}": tokens + read_inline_asset(ASSETS / "map.css", "</style"),
            "{{data}}": json_script(model),
            "{{script}}": script,
        },
    )
    path = Path.cwd() / ".context" / f"linear-dependency-map-{now:%Y%m%d-%H%M%S-%f}.html"
    write_page(path, page, mode=0o600, parent_mode=0o700)
    top = [
        dict(
            id=i.id,
            owner=i.owner,
            direct=len(i.blocks),
            reach=i.reach,
            grade=i.grade,
            start=i.start,
            lane=i.lane,
            owner_line=i.owner_line,
            review_revision=i.review_revision,
            frees=i.frees,
            frees_manual=i.frees_manual,
        )
        for i in blockers[:5]
    ]
    return {"path": str(path), **summary, "top": top}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        summary = build(json.loads(args.snapshot.read_text(encoding="utf-8")))
    except (ValueError, OSError) as error:
        print(f"Cannot build dependency map: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
