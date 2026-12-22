#!/usr/bin/env python3
"""Validate narrow semantic contracts used by guidance-oriented Bats tests."""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
from collections.abc import Callable


class ContractFailure(Exception):
    """Raised with a diagnostic that identifies the missing guidance contract."""


def _contains_term(text: str, term: str) -> bool:
    return (
        re.search(
            rf"(?<!\w){re.escape(term)}s?(?!\w)",
            text,
            re.IGNORECASE,
        )
        is not None
    )


def _markdown_section(text: str, heading_pattern: str) -> str:
    match = re.search(
        rf"(?ms)^##\s+{heading_pattern}\s*$\n(?P<body>.*?)(?=^##\s+|\Z)",
        text,
    )
    if match is None:
        raise ContractFailure(f"missing level-2 section matching /{heading_pattern}/")
    return match.group("body")


def _require_terms(label: str, text: str, terms: tuple[str, ...]) -> None:
    missing = [term for term in terms if not _contains_term(text, term)]
    if missing:
        raise ContractFailure(f"{label} is missing concepts: {', '.join(missing)}")


def _result_field_bullets(section: str) -> list[str]:
    result = re.search(
        r"(?m)^.*`INTERVIEW RESULT:`.*\ball of\b.*\n",
        section,
    )
    if result is None:
        raise ContractFailure("result schema is missing the INTERVIEW RESULT field list")

    bullets: list[str] = []
    current: list[str] = []
    started = False
    for line in section[result.end() :].splitlines():
        bullet = re.match(r"^[ \t]*-\s*(?P<body>.*)", line)
        if bullet:
            if current:
                bullets.append(" ".join(current))
            current = [bullet.group("body").strip()]
            started = True
        elif not started and not line.strip():
            continue
        elif current and line[:1].isspace() and line.strip():
            current.append(line.strip())
        else:
            break
    if current:
        bullets.append(" ".join(current))
    if not bullets:
        raise ContractFailure("result schema is missing the INTERVIEW RESULT field list")
    return bullets


def _is_affirmative_field(text: str) -> bool:
    return (
        re.search(
            r"\b(?:do not|don't|never|without|omit(?:s|ted|ting)?|exclud(?:e|es|ed|ing))\b|"
            r"\bnot\s+(?:validated|included|provided|reported|returned|recorded|present)\b",
            text,
            re.IGNORECASE,
        )
        is None
    )


def check_discovery_result_schema(path: pathlib.Path) -> None:
    section = _markdown_section(path.read_text(encoding="utf-8"), r"Interview Result")
    bullets = _result_field_bullets(section)
    contracts = {
        "hypothesis": ("validated", "hypothesis", "topic", "classification"),
        "decisions": ("decision", "rationale", "impact map", "source"),
        "non-goals": ("non-goal", "rationale", "divergence", "alignment"),
        "confidence": ("initial", "final", "percentage", "round"),
        "evidence profile": ("evidence", "ledger", "evidence-confidence", "profile"),
        "unresolved gaps": ("missing requirement", "risk", "source"),
    }
    for label, terms in contracts.items():
        if not any(
            _is_affirmative_field(bullet) and all(_contains_term(bullet, term) for term in terms) for bullet in bullets
        ):
            raise ContractFailure(f"result schema is missing field '{label}' (required concepts: {', '.join(terms)})")


def _action_is_negated(text: str, action_start: int) -> bool:
    sentence_start = max(text.rfind(delimiter, 0, action_start) for delimiter in (".", ";", "\n"))
    prefix = text[max(sentence_start + 1, action_start - 96) : action_start]
    return (
        re.search(
            r"\b(?:do|does|did|should|would|could|must|may|might|will|can)\s+"
            r"(?:not|never)\b(?:\s+\w+){0,4}\s+$",
            prefix,
            re.IGNORECASE,
        )
        is not None
        or re.search(r"\b(?:never|without)\b(?:\s+\w+){0,4}\s+$", prefix, re.IGNORECASE) is not None
    )


def _has_affirmative_action(text: str, action_pattern: str) -> bool:
    return any(
        not _action_is_negated(text, match.start()) for match in re.finditer(action_pattern, text, re.IGNORECASE)
    )


def _has_negated_action(text: str, action_pattern: str) -> bool:
    return any(_action_is_negated(text, match.start()) for match in re.finditer(action_pattern, text, re.IGNORECASE))


def _explicitly_prohibits(text: str, action_pattern: str) -> bool:
    return (
        re.search(
            rf"\b(?:without|do not|don't|never|neither)\b[^.;]*(?:{action_pattern})",
            text,
            re.IGNORECASE,
        )
        is not None
    )


def _require_standalone_refresh_contract(text: str) -> None:
    section = _markdown_section(text, r"Refresh a Drifted Standalone Plan")
    _require_terms(
        "standalone attachment self-update",
        section,
        (
            "source worktree to be clean",
            "Uncommitted in-scope drift cannot be represented by `Planned at`",
            "`TODO`, `READY`, `DRIFTED`, or `STALE`",
            "`BLOCKED` only for a detached generated plan with named blockers",
            "Reject any `## Workflow State` or `## Execution Result`",
            "no local branch, remote branch, or Pull Request",
            "Never ask the user to provide a refreshed, updated, or replacement plan",
            "creating only this child when absent",
            "temporary revision directory",
            "scope boundary",
            "dependency label",
            "execution-label",
            "canonical-filename",
            "approval to refresh stale evidence alone does not silently authorize a changed implementation boundary",
            "new `{plan-source-object-id}` and `{plan-set-id}`",
            "old source and archive remain unchanged provenance records",
            "set `{plan-input-mode}=archived`",
            "fetched `origin/{base-branch}` tip",
            "`HEAD` to equal that tip",
            "same commit that later seeds the implementation branch",
            "repeat the source-hash, plan/index status, lifecycle, clean-worktree, base-tip, "
            "local-branch, remote-branch, and Pull Request eligibility proofs",
            "Immediately before identity derivation or publication",
            "This repetition occurs after any separate boundary confirmation",
            "pass `git check-ignore`",
            "never copy secret values",
            "not a recovery path for `IN_PROGRESS`, `DONE`, `IMPLEMENTED`, `QUALITY_BLOCKED`, "
            "`COMPLETE`, or `PUBLISHED_BLOCKED` state",
            "never publish or treat a partial archive as valid",
            "every retained temporary or staging path",
            "stop without product edits",
        ),
    )

    required_actions = (
        ("require a clean source worktree", r"\brequire\b[^.;]*\bsource worktree\b[^.;]*\bclean\b"),
        (
            "require the fetched execution base",
            r"\brequire\b[^.;]*\bHEAD\b[^.;]*\bequal\b[^.;]*\btip\b",
        ),
        (
            "wait for refresh approval",
            r"\bwait\b[^.;]*\bexplicit approval\b[^.;]*\bbefore\b[^.;]*\bwriting\b",
        ),
        (
            "repeat eligibility proofs after approval",
            r"\brepeat\b[^.;]*\bsource-hash\b[^.;]*\bPull Request\b[^.;]*\bproofs\b",
        ),
        (
            "require ignored artifact paths",
            r"\brequire\b[^;]*\bpass\b[^;]*\bgit check-ignore\b",
        ),
        (
            "rerun scope closure",
            r"\brerun\b[^.;]*\bcomplete scope-closure procedure\b",
        ),
        (
            "wait for boundary confirmation",
            r"\bwait\b[^.;]*\bexplicit confirmation\b[^.;]*\bbefore publishing\b",
        ),
        (
            "report retained diagnostic paths",
            r"\breport\b[^.;]*\bevery retained temporary or staging path\b",
        ),
        ("stop without product edits", r"\bstop\b[^.;]*\bwithout product edits\b"),
        ("restart validation", r"\brestart\b[^.;]*\bStep 2\b"),
    )
    for action_label, action_pattern in required_actions:
        if not _has_affirmative_action(section, action_pattern) or _has_negated_action(section, action_pattern):
            raise ContractFailure(f"standalone attachment self-update must affirmatively {action_label}")

    replacement_pattern = r"ask\w*\b[^.;]*(?:refreshed|updated|replacement)\b[^.;]*(?:copy|plan)\b"
    if not _explicitly_prohibits(section, replacement_pattern) or _has_affirmative_action(section, replacement_pattern):
        raise ContractFailure("standalone attachment self-update must prohibit replacement-plan requests")


def check_standalone_refresh_guidance(path: pathlib.Path) -> None:
    _require_standalone_refresh_contract(path.read_text(encoding="utf-8"))


def _ordered_regex_anchors(text: str, anchors: tuple[tuple[str, str], ...], label: str) -> None:
    positions: list[tuple[str, int]] = []
    for anchor_name, pattern in anchors:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match is None:
            raise ContractFailure(f"{label} is missing anchor '{anchor_name}'")
        positions.append((anchor_name, match.start()))
    for index in range(len(positions) - 1):
        current = positions[index]
        following = positions[index + 1]
        if current[1] >= following[1]:
            raise ContractFailure(f"{label} is wrong: '{current[0]}' must precede '{following[0]}'")


def check_review_gate_order(path: pathlib.Path) -> None:
    section = _markdown_section(path.read_text(encoding="utf-8"), r"Applicability Evaluation")
    anchors = (
        (
            "regular code-review invocation",
            r"^\s*When active, invoke `trackbed:pr:code-review --parallel --inline`",
        ),
        (
            "convention-review invocation",
            r"^\s*When active, invoke `trackbed:pr:convention-review --inline`",
        ),
        (
            "overengineering-review invocation",
            r"^\s*When active in normal mode, invoke `trackbed:pr:overengineering-review` "
            r"with the exact sentinel-last arguments `--requirements \{work-requirements\}`",
        ),
        (
            "refactor-opportunities invocation",
            r"^\s*When active, invoke `trackbed:code:refactor-opportunities` with `pr`",
        ),
    )
    _ordered_regex_anchors(section, anchors, "ordered gate invocations")


def _section_body(text: str, heading_pattern: str) -> str:
    """Return a section of any level with its subsections. An empty pattern selects the whole document."""
    if not heading_pattern:
        return text
    body: list[str] = []
    level = 0
    fenced = False
    for line in text.splitlines():
        fenced ^= line.lstrip().startswith("```")
        heading = None if fenced else re.match(r"(#{1,6})\s+(.*)", line)
        if heading and level and len(heading[1]) <= level:
            break
        if level:
            body.append(line)
        elif heading and re.search(heading_pattern, heading[2], re.IGNORECASE):
            level = len(heading[1])
    if not level:
        raise ContractFailure(f"missing section matching /{heading_pattern}/")
    return "\n".join(body)


def _statements(section: str) -> list[str]:
    """Split a section into paragraphs, list items, and table rows, joining wrapped lines."""
    statements: list[str] = []
    joinable = False
    for line in section.splitlines():
        starts_statement = re.match(r"\s*(?:[-*+]|\d+\.|\|)\s", line) is not None
        if line.strip() and joinable and not starts_statement:
            statements[-1] += " " + line.strip()
        elif line.strip():
            statements.append(line.strip())
        joinable = bool(line.strip())
    return statements


def _bounded(word: str) -> str:
    """Match a literal token without extending it into a longer word."""
    before = r"(?<!\w)" if word[:1].isalnum() else ""
    after = r"(?!\w)" if word[-1:].isalnum() else ""
    return before + re.escape(word) + after


def _concept_pattern(concept: str) -> str:
    """Match any `|` alternative of a concept. Plain words also match their common inflections."""
    alternatives = []
    for alternative in concept.split("|"):
        words = []
        for word in alternative.split():
            stem = re.sub(r"(?:ing|ed|es|e|s|y)$", "", word) if word.isalpha() and len(word) >= 5 else ""
            words.append(rf"(?<!\w){re.escape(stem)}\w{{0,4}}(?!\w)" if len(stem) >= 4 else _bounded(word))
        alternatives.append(r"\s+".join(words))
    return "|".join(alternatives)


def check_concepts(path: pathlib.Path, heading_pattern: str, concepts: list[str]) -> None:
    """Require one statement of the section to name every concept, in any order."""
    statements = _statements(_section_body(path.read_text(encoding="utf-8"), heading_pattern))
    fewest_missing = concepts
    for statement in statements:
        missing = [item for item in concepts if not re.search(_concept_pattern(item), statement, re.IGNORECASE)]
        if not missing:
            return
        if len(missing) < len(fewest_missing):
            fewest_missing = missing
    where = f"section /{heading_pattern}/ of {path}" if heading_pattern else str(path)
    raise ContractFailure(
        f"no single statement in {where} names all of: {', '.join(concepts)}. "
        f"The closest one is missing: {', '.join(fewest_missing)}"
    )


Check = Callable[[pathlib.Path], None]

CHECKS: dict[str, Check] = {
    "discovery-result-schema": check_discovery_result_schema,
    "review-gate-order": check_review_gate_order,
    "standalone-refresh-guidance": check_standalone_refresh_guidance,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("check", choices=sorted([*CHECKS, "concepts"]))
    parser.add_argument("path", type=pathlib.Path)
    parser.add_argument("section", nargs="?", help="heading regex for `concepts`; empty selects the whole document")
    parser.add_argument("concepts", nargs="*", help="concepts one statement must name, with `|` alternatives")
    # A concept can look like an option, such as `--force-with-lease`.
    arguments = sys.argv[1:]
    if arguments[:1] == ["concepts"]:
        arguments.insert(1, "--")
    args = parser.parse_args(arguments)
    if (args.check == "concepts") != bool(args.concepts):
        parser.error("`concepts` needs a section and at least one concept; other checks take only a path")
    try:
        if args.check == "concepts":
            check_concepts(args.path, args.section, args.concepts)
        else:
            CHECKS[args.check](args.path)
    except (ContractFailure, OSError, UnicodeError) as error:
        print(f"contract check failed: {error}", file=sys.stderr)
        return 1
    print(f"contract check passed: {args.check}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
