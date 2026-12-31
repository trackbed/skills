#!/usr/bin/env python3
"""Decide whether a user message confirms submitting the prepared GitHub review.

trackbed:pr:github-review is report-only by default. It may submit the prepared
review only after the user sends a separate message that names the action, the
Pull Request, and the review event, for example:

    Post the prepared review to PR 8683 as request changes

Usage: check-submit-confirmation.py --pr <number> --repo <owner/name> < message.txt

Reads the user's message verbatim on stdin. On acceptance, prints the GitHub
review event (REQUEST_CHANGES, COMMENT, or APPROVE) and exits 0. Otherwise
prints the reason to stderr and exits 1. Exits 2 on usage errors.

The check is deliberately strict. A request to review (even one that also asks
to post), an invocation of this skill, a bare "yes", a question, a conditional
or negated sentence, a message naming another Pull Request, or one naming zero
or several events is refused, so the skill asks the user to restate the action
instead of guessing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from review_reply import parse_review_reply  # noqa: E402

# Match the entire instruction. In "post the review #8683 when I approve",
# the event belongs to a condition, even though the action and target match.
# The parser replaces each target with # and preserves any PR label.
CONFIRMATION = re.compile(
    r"(?:please\s+)?(?:post|submit|publish|send)\s+"
    r"(?:(?:the\s+(?:prepared\s+)?|prepared\s+)review(?:\s+(?:to|on|for))?|review\s+(?:to|on|for))"
    r'[\s:("]+(?:(?:pr|pull\s+request)\s+)?#[\s,):"]+'
    r"(?:(?P<REQUEST_CHANGES>(?:as\s+)?(?:request(?:ing|ed)?[\s_-]+changes|changes[\s_-]+requested))"
    r"|(?P<APPROVE>(?:as\s+)?approv(?:e|ed|al|ing))"
    r"|(?P<COMMENT>as\s+(?:an?\s+)?comment(?:\s+review)?|(?:as\s+)?comment[\s_-]+only))"
    r"(?:\s+please)?",
    re.IGNORECASE,
)
# Count bare numbers in lists, but keep requiring an explicit PR reference
# before a number can authorize a direct submission.
EXPLICIT_PR = re.compile(r"(?:\b(?:pr|pull\s+request)|#|/pull/)\s*\d+\b", re.IGNORECASE)
EXAMPLE = "Post the prepared review to PR {pr} as request changes | as comment | as approve"


def confirmed_event(text: str, pr: str, repo: str) -> str:
    """Return the requested event or raise ValueError with the refusal reason."""
    words, numbers = parse_review_reply(text, repo)
    if numbers != [pr] or not EXPLICIT_PR.search(text):
        raise ValueError(f"the message must name only PR {pr}")
    match = CONFIRMATION.fullmatch(words.strip())
    if not match or not match.lastgroup:
        raise ValueError("the message must be one immediate submission with exactly one review event")
    return match.lastgroup


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pr", required=True, help="the Pull Request number the prepared review targets")
    parser.add_argument("--repo", required=True, help="the owner/name repository the prepared review targets")
    args = parser.parse_args(argv)
    pr = args.pr.lstrip("#")
    if not pr.isdigit() or not re.fullmatch(r"[^/\s]+/[^/\s]+", args.repo):
        print(
            f"Expected a Pull Request number and owner/name repository, got '{args.pr}' and '{args.repo}'.",
            file=sys.stderr,
        )
        return 2

    try:
        event = confirmed_event(sys.stdin.read(), pr, args.repo)
    except ValueError as reason:
        print(f"Not a confirmation: {reason}. Ask the user to send: {EXAMPLE.format(pr=pr)}", file=sys.stderr)
        return 1

    print(event)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
