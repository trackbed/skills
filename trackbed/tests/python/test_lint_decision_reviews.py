from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.checks.decision_reviews import check_decision_reviews, review_records  # noqa: E402
from lint_skill_contracts.checks.types import CheckResult, LintContext  # noqa: E402
from lint_skill_contracts.registry_types import Registry  # noqa: E402

GLOB = "docs/decisions/*.md"
RECORD = "docs/decisions/2026-01-01-example.md"
DUE = dt.date(2026, 3, 10)


class DecisionReviewTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def record(self, status: str, review: str = "", body: str = "") -> None:
        path = self.root / RECORD
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Example\n\n- Status: {status}\n{review}\n## Context\n\n{body}\n", encoding="utf-8")

    def check(self, today: dt.date) -> CheckResult:
        return review_records(self.root, GLOB, today)

    def test_warns_from_the_day_after_the_review_date(self) -> None:
        self.record("PROPOSED", "- Decision review: 2026-03-10\n")
        self.assertEqual(self.check(DUE), CheckResult())
        result = self.check(DUE + dt.timedelta(days=1))
        self.assertEqual(result.failures, [])
        self.assertEqual(
            result.warnings,
            [
                f"decision reviews: {RECORD} is still PROPOSED after its review date 2026-03-10; "
                "ask the maintainer to accept, reject, or re-date it"
            ],
        )

    def test_a_note_about_the_earlier_date_does_not_change_the_review_date(self) -> None:
        self.record("PROPOSED", "- Decision review: 2026-03-10 (re-dated from 2026-01-05)\n")
        self.assertEqual(self.check(DUE), CheckResult())

    def test_a_settled_record_is_never_overdue(self) -> None:
        for status in ("ACCEPTED", "SUPERSEDED", "DEPRECATED"):
            with self.subTest(status=status):
                self.record(status, "- Decision review: 2026-03-10\n")
                self.assertEqual(self.check(dt.date(2030, 1, 1)), CheckResult())

    def test_a_record_without_a_review_date_is_left_alone(self) -> None:
        self.record("PROPOSED", body="- Decision review: 2020-01-01")
        self.assertEqual(self.check(dt.date(2030, 1, 1)), CheckResult())

    def test_fails_when_the_review_line_has_no_real_date(self) -> None:
        for value in ("", " soon", " 2026-02-30", " March 2026"):
            with self.subTest(value=value):
                self.record("PROPOSED", f"- Decision review:{value}\n")
                self.assertEqual(
                    self.check(DUE).failures,
                    [f"decision reviews: {RECORD} needs a real YYYY-MM-DD date after 'Decision review:'"],
                )

    def test_reads_its_pattern_from_the_registry(self) -> None:
        self.record("PROPOSED", "- Decision review: 2020-01-01\n")
        for section, warnings, failures in (
            ({"decision_reviews": {"glob": GLOB}}, 1, 0),
            ({}, 0, 0),
            ({"decision_reviews": {}}, 0, 1),
            ({"decision_reviews": []}, 0, 1),
        ):
            with self.subTest(section=section):
                result = check_decision_reviews(LintContext(self.root, cast(Registry, section), {}))
                self.assertEqual((len(result.warnings), len(result.failures)), (warnings, failures))


if __name__ == "__main__":
    unittest.main()
