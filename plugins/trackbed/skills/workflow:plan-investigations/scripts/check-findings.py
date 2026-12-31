#!/usr/bin/env python3
"""Check a merged INVESTIGATION_FINDINGS.md against the breakdown-ready findings schema.

  check-findings.py REPORT

Checks the provenance fields, each finding's required fields and scales, the IF-NNN numbering, and that every location
exists at the scanned commit. Lists pairs of findings that share a location under `overlaps`, as possible duplicates
for the skill to judge. Reads the report and Git objects, and writes nothing. Prints one JSON document. Exit codes:
0 `ok`; 1 `problems` or `blocked`; 2 `error`.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from command_gates import GatedCommands, JsonArgumentParser, Stop, emit, usage_error  # noqa: E402

COMMANDS = GatedCommands(report_argv=False)
EXIT_CODES = {"ok": 0, "problems": 1, "blocked": 1, "error": 2}
MARKER = "<!-- trackbed:workflow:plan-investigations -->"
PROVENANCE = ("Producer", "Scope", "Scanned commit", "Working tree", "Base branch", "Generated", "Schema")
SCHEMA = "breakdown-ready-findings v1"
INFERRED = r"(?:UNVERIFIED: )?"
FIELDS = {
    "Severity": re.compile(INFERRED + r"(?:critical|high|medium|low|suggestion)(?: \(native: .+\))?"),
    "Confidence": re.compile(INFERRED + r"(?:HIGH|MED|LOW)"),
    "Locations": re.compile(r".+"),
    "Evidence": re.compile(r".+"),
    "Suggested fix": re.compile(r".+"),
    "Effort": re.compile(INFERRED + r"[SML]"),
    "Sources": re.compile(r".+"),
}
HOLISTIC = "none — holistic"
FIELD_RE = re.compile(r"^- \*\*([^*]+):\*\* *(.*)$")
LOCATION_RE = re.compile(r"`?(?P<path>[^`]+?):(?P<start>[1-9][0-9]*)(?:-(?P<end>[1-9][0-9]*))?`?")
HEADING_RE = re.compile(r"^### (IF-[0-9]{3,}): \S")


def section(lines: Sequence[str], title: str) -> list[str] | None:
    """The lines between a level-two heading and the next one."""
    if f"## {title}" not in lines:
        return None
    start = lines.index(f"## {title}") + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    return list(lines[start:end])


def read_fields(lines: Sequence[str]) -> dict[str, str]:
    matches = (FIELD_RE.match(line) for line in lines)
    return {match[1]: match[2].strip() for match in matches if match}


class Commit:
    """Line counts of files at one commit, read once each."""

    def __init__(self, root: Path, commit: str) -> None:
        self.root = root
        self.commit = commit
        self.lengths: dict[str, int | None] = {}

    def length(self, path: str) -> int | None:
        if path not in self.lengths:
            result = COMMANDS.git(self.root, "cat-file", "blob", f"{self.commit}:{path}", ok=(0, 128))
            self.lengths[path] = len(result.stdout.splitlines()) if result.returncode == 0 else None
        return self.lengths[path]


def check_locations(value: str, commit: Commit, problems: list[str]) -> list[tuple[str, int, int]]:
    """Record each bad location as a problem and return the good ones as path and line range."""
    spans: list[tuple[str, int, int]] = []
    for location in value.split("; "):
        match = LOCATION_RE.fullmatch(location.strip())
        if match is None:
            problems.append(f"location {location!r} is not path:line or path:start-end")
            continue
        path, start = match["path"], int(match["start"])
        end = int(match["end"] or start)
        length = commit.length(path)
        if length is None:
            problems.append(f"{path} does not exist at the scanned commit")
        elif end < start or end > length:
            problems.append(f"{location} is outside {path}, which has {length} lines")
        else:
            spans.append((path, start, end))
    return spans


def split_findings(lines: Sequence[str]) -> list[tuple[str, list[str]]]:
    findings: list[tuple[str, list[str]]] = []
    for line in lines:
        if line.startswith("### "):
            findings.append((line, []))
        elif findings:
            findings[-1][1].append(line)
    return findings


def check_provenance(lines: Sequence[str], root: Path, problems: list[dict[str, str]]) -> str:
    """Check the provenance fields and return the scanned commit; without one, no location can be checked."""
    fields = read_fields(section(lines, "Report Provenance") or [])
    for name in PROVENANCE:
        if not fields.get(name):
            problems.append({"where": "Report Provenance", "problem": f"{name} is missing"})
    if fields.get("Schema", SCHEMA).strip("`") != SCHEMA:
        problems.append({"where": "Report Provenance", "problem": f"Schema must be {SCHEMA}"})
    if fields.get("Working tree", "clean") != "clean":
        problems.append({"where": "Report Provenance", "problem": "Working tree must be clean"})
    commit = fields.get("Scanned commit", "").strip("`")
    resolved = b""
    if re.fullmatch(r"[0-9a-f]{40,64}", commit):
        resolved = COMMANDS.git(root, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}", ok=(0, 1, 128)).stdout
    if resolved.decode("ascii", "replace").strip() != commit or not commit:
        raise Stop("commit_unknown", "Scanned commit is not a full commit ID in this repository.")
    return commit


def share_lines(left: Sequence[tuple[str, int, int]], right: Sequence[tuple[str, int, int]]) -> bool:
    return any(a[0] == b[0] and a[1] <= b[2] and b[1] <= a[2] for a in left for b in right)


def check(report: Path) -> dict[str, object]:
    """Collect every problem in the report, so one run shows all that needs fixing."""
    try:
        lines = report.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise usage_error("report_unreadable", f"Cannot read {report}: {error}") from error
    root = Path(COMMANDS.git(None, "rev-parse", "--show-toplevel").stdout.decode("utf-8").strip())
    problems: list[dict[str, str]] = []
    if MARKER not in [line for line in lines if line][1:2]:
        problems.append({"where": "title", "problem": f"the line below the title must be {MARKER}"})
    commit = Commit(root, check_provenance(lines, root, problems))
    body = section(lines, "Breakdown-Ready Finding Data")
    if body is None:
        problems.append({"where": "report", "problem": "## Breakdown-Ready Finding Data is missing"})
        body = []
    findings = split_findings(body)
    if not findings and "None." not in body:
        problems.append({"where": "report", "problem": "write None. when there are no findings"})
    spans: dict[str, list[tuple[str, int, int]]] = {}
    for number, (heading, content) in enumerate(findings, start=1):
        expected = f"IF-{number:03d}"
        match = HEADING_RE.match(heading)
        found: list[str] = []
        if match is None or match[1] != expected:
            found.append(f"heading must start with '### {expected}: ' and a title")
        fields = read_fields(content)
        for name, pattern in FIELDS.items():
            if name not in fields:
                found.append(f"{name} is missing")
            elif not pattern.fullmatch(fields[name]):
                found.append(f"{name} has an invalid value: {fields[name]!r}")
        locations = fields.get("Locations", "")
        if locations == HOLISTIC:
            if fields.get("Confidence") not in ("LOW", "UNVERIFIED: LOW"):
                found.append("a finding without a location needs LOW confidence")
        elif locations:
            spans[expected] = check_locations(locations, commit, found)
        problems.extend({"where": expected, "problem": problem} for problem in found)
    overlaps = [[a, b] for a, b in combinations(spans, 2) if share_lines(spans[a], spans[b])]
    return {"findings": len(findings), "problems": problems, "overlaps": overlaps}


def main(argv: Sequence[str] | None = None) -> int:
    parser = JsonArgumentParser(prog="check-findings.py", description="Check a merged findings report.")
    parser.add_argument("report", type=Path)
    try:
        result = check(parser.parse_args(argv).report)
        return emit("problems" if result["problems"] else "ok", result, EXIT_CODES)
    except Stop as stop:
        return emit(stop.status, {"reason": stop.reason, "message": stop.message}, EXIT_CODES)


if __name__ == "__main__":
    sys.exit(main())
